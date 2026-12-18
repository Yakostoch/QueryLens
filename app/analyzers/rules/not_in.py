"""Реализация правила not_in."""

import re

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, predicate_finding
from app.analyzers.plan_binding import find_subplan
from app.analyzers.source_binding import column_nullability, is_correlated, resolve_direct_column
from app.analyzers.sql_structure import (
    expression_clause,
    query_sources,
    split_conjunctions,
    unwrap_parentheses,
)


# AP05: проверяет допустимость NULL по обе стороны NOT IN и семантику подзапроса.
def check_not_in(outer, node, sid, tree, select_ids, metadata, plan, cte_names):
    f = predicate_finding("AP05", node, sid)
    f.update(
        outer_nullability="unknown",
        inner_nullability="unknown",
        is_correlated=None,
        rewrite_equivalence="not_established",
        subplan_kind="unknown",
        subplan_mapping_status="unknown",
        inner_plan_rows=None,
        predicate_plan_roles=[],
    )
    in_ = node.this
    query = in_.args.get("query")
    inner = query.this if isinstance(query, exp.Subquery) else query
    key = unwrap_parentheses(in_.this)
    if (
        not isinstance(inner, exp.Select)
        or len(inner.expressions) != 1
        or not isinstance(key, exp.Column)
    ):
        f["evidence"].append(
            "Многоколоночное или непрямое сравнение требует отдельной проверки NULL."
        )
        return f
    inner_key = inner.expressions[0]
    if isinstance(inner_key, exp.Alias):
        inner_key = inner_key.this
    inner_key = unwrap_parentheses(inner_key)
    outer_resolved = resolve_direct_column(outer, sid, key, metadata, cte_names)
    inner_resolved = resolve_direct_column(
        inner, select_ids[id(inner)], inner_key, metadata, cte_names
    )
    f["outer_nullability"], outer_proof = column_nullability(outer, key, outer_resolved, metadata)
    f["inner_nullability"], inner_proof = column_nullability(
        inner, inner_key, inner_resolved, metadata
    )
    f["nullability_evidence"] = {"outer": outer_proof, "inner": inner_proof}
    if isinstance(inner_key, exp.Null):
        f["inner_nullability"] = "nullable_or_unproven"
    f["is_correlated"] = is_correlated(inner, outer_resolved, inner_resolved)
    producer = find_subplan(inner_resolved, plan["nodes"])
    if producer:
        f.update(
            subplan_mapping_status="inner_source_matched", inner_plan_rows=producer.get("plan_rows")
        )
        name = producer["subplan_name"]
        for n in plan["nodes"]:
            for role, condition in n.get("conditions", {}).items():
                if re.search(r"\b" + re.escape(name) + r"\b", condition):
                    f["predicate_plan_roles"].append(
                        dict(path=n["path"], role=role, condition=condition)
                    )
                    f["subplan_kind"] = (
                        "hashed SubPlan"
                        if re.search(r"\bhashed\s+" + re.escape(name) + r"\b", condition)
                        else "SubPlan"
                    )
    if f["outer_nullability"] != "not_null" or f["inner_nullability"] != "not_null":
        f["status"] = "null_semantics_requires_review"
        f["recommendations"].append(
            "Проверьте требуемую обработку NULL. NOT IN не заменяется на NOT EXISTS автоматически; пустой внутренний результат тоже важен."
        )
        return f
    f["status"] = "nonnull_keys_established"
    unsupported = (
        outer is not tree
        or len(select_ids) != 2
        or expression_clause(node) != "where"
        or outer.args.get("with_") is not None
        or f["is_correlated"] is not False
    )
    unsupported = unsupported or any(
        inner.args.get(k) is not None
        for k in ("limit", "offset", "group", "having", "distinct", "order", "with_")
    )
    unsupported = unsupported or len(list(inner.find_all(exp.Select))) != 1
    unsupported = unsupported or not any(
        x is node for x in split_conjunctions(outer.args["where"].this)
    )
    unsupported = unsupported or any(
        isinstance(x, exp.Func) and not isinstance(x, (exp.Connector, exp.Exists))
        for x in inner.walk()
    )
    unsupported = unsupported or any(
        isinstance(x, (exp.Add, exp.Sub, exp.Mul, exp.Div, exp.Mod)) for x in inner.walk()
    )
    for resolved in (outer_resolved, inner_resolved):
        data = (
            resolved[1].get("diagnostics", {}).get("sources", {}).get("relation", {}).get("data")
            or {}
        )
        unsupported = (
            unsupported
            or data.get("relation_kind") != "r"
            or data.get("row_security_enabled") is not False
        )
    types = [r[2]["type"] for r in (outer_resolved, inner_resolved)]
    builtin = {"integer", "bigint", "smallint", "text", "uuid", "boolean", "date"}
    unsupported = unsupported or types[0] != types[1] or types[0] not in builtin
    if unsupported:
        f["evidence"].append(
            "Отсутствие NULL установлено, но форма/типы/свойства запроса требуют отдельной проверки переписывания."
        )
        return f
    # Меняем внутренний псевдоним, чтобы ссылки не смешались с внешними.
    existing = {x.alias_or_name for x in tree.find_all(exp.Table)}
    alias = "ql_notin_1"
    while alias in existing:
        alias += "x"
    inner_copy = inner.copy()
    inner_source = query_sources(inner_copy)[0]
    old = inner_source.alias_or_name
    inner_source.set("alias", exp.TableAlias(this=exp.to_identifier(alias, quoted=True)))
    for column in inner_copy.find_all(exp.Column):
        if not column.table or column.table == old:
            column.set("table", exp.to_identifier(alias, quoted=True))
            column.set("db", None)
            column.set("catalog", None)
    equality = exp.EQ(
        this=exp.column(inner_key.name, table=alias, quoted=True),
        expression=exp.column(key.name, table=outer_resolved[0].alias_or_name, quoted=True),
    )
    where = inner_copy.args.get("where")
    inner_copy.set("where", exp.Where(this=exp.and_(where.this, equality) if where else equality))
    inner_copy.set("expressions", [exp.Literal.number(1)])
    result = tree.copy()
    target = next(
        x
        for x in result.find_all(exp.Not)
        if isinstance(x.this, exp.In) and x.sql(dialect="postgres") == node.sql(dialect="postgres")
    )
    target.replace(exp.Not(this=exp.Exists(this=inner_copy)))
    f.update(
        status="not_exists_candidate",
        rewrite_equivalence="conditional_nonnull_plain_case",
        candidate_sql=result.sql(dialect="postgres"),
    )
    f["recommendations"].append(
        "Сравните кандидат NOT EXISTS при подтверждённых ненулевых ключах; проверьте операторы и результат. Ускорение не гарантировано."
    )
    return f


# Проверяет NOT IN с подзапросом, используя общие сведения об источниках и NULL.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for node in context.tree.walk():
        if (
            not isinstance(node, exp.Not)
            or not isinstance(node.this, exp.In)
            or node.this.args.get("query") is None
        ):
            continue
        select = node.find_ancestor(exp.Select)
        if select is not None:
            data = check_not_in(
                select,
                node,
                context.select_ids[id(select)],
                context.tree,
                context.select_ids,
                context.metadata,
                context.plan,
                context.cte_names,
            )
            findings.append(Finding(data, (context.walk_order[id(node)],)))
    return findings
