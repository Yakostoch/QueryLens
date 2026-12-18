"""Реализация правила sort."""

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, operation_finding
from app.analyzers.plan_binding import attach_plan_evidence
from app.analyzers.sql_structure import expression_sql


# AP07: ищет сортировку результата в плане и оценивает объём её входа.
def check_sort(select, sid, simple, nodes):
    f = operation_finding("AP07", select.args["order"], sid)
    f.update(
        order_by_keys=[expression_sql(x) for x in select.args["order"].expressions],
        limit_expression=expression_sql(select.args.get("limit")),
        matching_order_index="unknown",
    )
    if not simple:
        return f
    sort_nodes = [n for n in nodes if n["node_type"] in {"Sort", "Incremental Sort"}]
    unambiguous = not (
        select.args.get("distinct")
        or select.args.get("group")
        or list(select.find_all(exp.Window))
        or any(isinstance(x, exp.AggFunc) for x in select.walk())
    )
    if unambiguous and len(sort_nodes) == 1:
        attach_plan_evidence(f, sort_nodes, nodes)
        f["status"] = "sort_input_observed"
    elif not sort_nodes:
        f["status"] = "no_explicit_sort"
        f["evidence"].append(
            "Отдельной сортировки нет; порядок может поступать из доступа или быть упрощён. Это не доказательство дешёвого запроса."
        )
    else:
        f["status"] = "sort_purpose_mapping_unknown"
        f["candidate_sort_paths"] = [n["path"] for n in sort_nodes]
    f["sort_details"] = [
        dict(
            path=n["path"],
            sort_keys=n.get("sort_keys"),
            presorted_keys=n.get("presorted_keys"),
            sort_method=n.get("sort_method"),
            sort_space_type=n.get("sort_space_type"),
            sort_space_used=n.get("sort_space_used"),
        )
        for n in sort_nodes
    ]
    f["recommendations"].append(
        "Проверьте вход сортировки и индекс для требуемого порядка. LIMIT допустим только по задаче; work_mem оценивается после измерения выхода на диск."
    )
    return f


# Проверяет операцию sort в каждой подготовленной области SELECT.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        if scope.expression.args.get("order") is not None:
            data = check_sort(scope.expression, scope.scope_id, scope.simple, context.pipeline)
            if data is not None:
                findings.append(Finding(data, (scope.index, 1, 0)))
    if isinstance(context.tree, exp.SetOperation) and context.tree.args.get("order") is not None:
        data = operation_finding("AP07", context.tree.args["order"], None)
        findings.append(Finding(data, (len(context.scopes), 0, 0)))
    return findings


# Выбирает сортировку результата, исключая внутренние порядки других конструкций.
def candidates(syntax):
    return [item for item in syntax["features"]["orders"] if item["purpose"] == "query"], False
