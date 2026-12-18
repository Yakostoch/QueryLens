"""Реализация правила count_exists."""

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, volume_finding
from app.analyzers.plan_binding import plan_children, plan_metrics
from app.analyzers.source_binding import resolve_table
from app.analyzers.sql_structure import (
    inside_window,
    nonnegative_integer,
    query_sources,
    unwrap_parentheses,
)


# Определяет, используется ли COUNT только для проверки наличия строк.
def boolean_count_usage(select, count):
    if len(select.expressions) != 1:
        return None
    projection = select.expressions[0]
    expression = projection.this if isinstance(projection, exp.Alias) else projection
    expression = unwrap_parentheses(expression)
    count_on_left = (
        isinstance(expression.this, exp.Count) if isinstance(expression, exp.Binary) else False
    )
    count_on_right = (
        isinstance(expression.expression, exp.Count)
        if isinstance(expression, exp.Binary)
        else False
    )
    if count_on_left:
        n = nonnegative_integer(expression.expression)
        if (
            isinstance(expression, exp.GT)
            and n == 0
            or isinstance(expression, exp.GTE)
            and n == 1
            or isinstance(expression, exp.NEQ)
            and n == 0
        ):
            return True
        if isinstance(expression, exp.EQ) and n == 0:
            return False
    if count_on_right:
        n = nonnegative_integer(expression.this)
        if isinstance(expression, exp.LT) and n == 0:
            return True
        if isinstance(expression, exp.EQ) and n == 0:
            return False
    return None


# AP11: отличает подсчёт для проверки существования от требуемого точного количества.
def check_count(select, count, sid, is_root, metadata, cte_names, plan, consumer):
    f = volume_finding("AP11", count.sql(dialect="postgres"), sid)
    f.update(
        count_usage="unknown",
        count_scope="aggregate",
        rewrite_equivalence="not_established",
        candidate_sql=None,
        candidate_requires_review=True,
        count_input_rows=None,
        node_metrics=None,
        count_kind="star" if isinstance(count.this, exp.Star) else "expression",
        count_argument=count.this.sql(dialect="postgres") if count.this is not None else None,
    )
    wanted = boolean_count_usage(select, count)
    if wanted is not None:
        f["count_usage"] = "existence_only"
    elif (
        not is_root
        and len(select.expressions) == 1
        and isinstance(unwrap_parentheses(select.expressions[0]), exp.Count)
        and isinstance(select.parent, exp.Subquery)
        and isinstance(select.parent.parent, exp.GT)
        and select.parent.parent.this is select.parent
        and nonnegative_integer(select.parent.parent.expression) == 0
    ):
        f["count_usage"] = "existence_only"
    elif consumer.get("count_usage") == "existence_only":
        f["count_usage"] = "consumer_existence_numeric_result"
    elif consumer.get("count_usage") == "exact_count":
        f["count_usage"] = "exact_count"
    if wanted is None and len(select.expressions) == 1:
        projection = select.expressions[0]
        projection = unwrap_parentheses(
            projection.this if isinstance(projection, exp.Alias) else projection
        )
        if isinstance(projection, (exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE)) and (
            isinstance(projection.this, exp.Count)
            and nonnegative_integer(projection.expression) is not None
            or isinstance(projection.expression, exp.Count)
            and nonnegative_integer(projection.this) is not None
        ):
            f["count_usage"] = "threshold"
    if not is_root:
        f.update(status="nested_count_requires_plan_mapping")
        return f
    if plan["nodes"][0]["node_type"] == "Aggregate":
        node = plan["nodes"][0]
        children = plan_children(node, plan["nodes"])
        f["node_metrics"] = plan_metrics(node)
        f["count_input_rows"] = children[0].get("plan_rows") if len(children) == 1 else None
    if f["count_usage"] == "exact_count":
        f["status"] = "exact_count_required"
        return f
    if f["count_usage"] == "threshold":
        f["status"] = "quantity_threshold_required"
        return f
    unsupported = any(
        select.args.get(k) is not None
        for k in ("group", "having", "limit", "offset", "distinct", "with_", "order")
    )
    unsupported = (
        unsupported
        or len(list(select.find_all(exp.Select))) != 1
        or len(query_sources(select)) != 1
    )
    unsupported = unsupported or any(isinstance(x, exp.Window) for x in select.walk())
    if unsupported:
        f.update(status="aggregate_semantics_requires_review")
        return f
    if wanted is None:
        f["status"] = (
            "consumer_contract_change_required"
            if f["count_usage"] == "consumer_existence_numeric_result"
            else "count_purpose_unknown"
        )
        f["recommendations"].append(
            "Сохраните COUNT, если нужно число. Проверка существования требует известного назначения и контракта результата."
        )
        return f
    if not isinstance(count.this, exp.Star):
        f["status"] = "count_argument_requires_review"
        f["evidence"].append(
            "COUNT(выражение) не учитывает NULL. Простой EXISTS с прежним WHERE может изменить результат."
        )
        f["recommendations"].append(
            "Проверьте NULL и свойства аргумента COUNT; готовая замена на EXISTS не формируется."
        )
        return f
    # Сложные выражения требуют отдельной проверки семантики.
    functions = [
        x
        for x in select.walk()
        if isinstance(x, exp.Func) and not isinstance(x, (exp.Count, exp.Connector))
    ]
    filtered = any(isinstance(x, exp.Filter) for x in select.walk())
    table = resolve_table(query_sources(select)[0], sid, metadata, cte_names)
    relation = (table or {}).get("diagnostics", {}).get("sources", {}).get("relation", {})
    source_data = relation.get("data") or {}
    physical = relation.get("status") == "ok" and source_data.get("relation_kind") == "r"
    rls = source_data.get("row_security_enabled")
    maths = any(isinstance(x, (exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod)) for x in select.walk())
    if functions or filtered or maths or not physical or rls is not False:
        f["status"] = "existence_rewrite_requires_more_semantics"
        f["recommendations"].append(
            "Булева проверка допускает рассмотрение EXISTS; свойства источника, RLS и выражений требуют отдельной проверки."
        )
        return f
    inner = select.copy()
    inner.set("expressions", [exp.Literal.number(1)])
    exists = exp.Exists(this=inner)
    if not wanted:
        exists = exp.Not(this=exists)
    projection = select.expressions[0]
    alias = projection.alias if isinstance(projection, exp.Alias) else "?column?"
    candidate = exp.select(exp.alias_(exists, alias, quoted=True))
    f.update(
        status="boolean_existence_candidate",
        rewrite_equivalence="conditional_plain_case",
        candidate_sql=candidate.sql(dialect="postgres"),
    )
    f["evidence"].append(
        "Результат используется как булева проверка; точное число не возвращается."
    )
    f["recommendations"].append(
        "Сравните кандидат с EXISTS. Он требует проверки операторов, прав и результата; ускорение не гарантировано, особенно без совпадений."
    )
    return f


# Проверяет обычные COUNT, принадлежащие текущему SELECT, с учётом потребителя результата.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        for index, count in enumerate(scope.expression.find_all(exp.Count)):
            if count.find_ancestor(exp.Select) is scope.expression and not inside_window(count):
                data = check_count(
                    scope.expression,
                    count,
                    scope.scope_id,
                    scope.is_root,
                    context.metadata,
                    context.cte_names,
                    context.plan,
                    context.consumer_context,
                )
                findings.append(Finding(data, (scope.index, 2, index)))
    return findings


# Выбирает обычные COUNT, оставляя оконные выражения правилу AP14.
def candidates(syntax):
    return [
        item for item in syntax["features"]["counts"] if item.get("count_scope") != "window"
    ], False
