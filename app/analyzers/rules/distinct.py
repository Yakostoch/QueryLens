"""Реализация правила distinct."""

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, operation_finding
from app.analyzers.plan_binding import attach_plan_evidence
from app.analyzers.source_binding import unique_projection_key
from app.analyzers.sql_structure import expression_sql


# AP06: сопоставляет DISTINCT с устранением повторов в плане и уникальностью проекции.
def check_distinct(select, sid, simple, nodes, metadata, ctes):
    node = select.args["distinct"]
    f = operation_finding("AP06", node, sid)
    f.update(
        distinct_kind="DISTINCT ON" if node.args.get("on") is not None else "DISTINCT",
        projection=[expression_sql(x) for x in select.expressions],
        uniqueness_proven=None,
    )
    if not simple:
        return f
    dedup = [
        n
        for n in nodes
        if n["node_type"] == "Unique"
        or n["node_type"] == "Aggregate"
        and n.get("strategy") in {"Hashed", "Sorted"}
    ]
    # Aggregate также обслуживает GROUP BY и агрегаты с DISTINCT.
    aggregates = [x for x in select.walk() if isinstance(x, exp.AggFunc)]
    if select.args.get("group") or aggregates:
        f["evidence"].append("Группировка или агрегаты мешают однозначно приписать узлы DISTINCT.")
    else:
        attach_plan_evidence(f, dedup, nodes)
        f["status"] = "dedup_plan_observed" if dedup else "dedup_node_not_observed"
    if node.args.get("on") is not None:
        f["status"] = "distinct_on_requires_order_semantics"
        f["evidence"].append(
            "DISTINCT ON выбирает строку группы с учётом порядка; удаление не предлагается."
        )
    elif not aggregates and not list(select.find_all(exp.Window)):
        keys = unique_projection_key(select, sid, metadata, ctes)
        if keys:
            f.update(
                status="projection_unique_by_primary_key", uniqueness_proven=True, unique_key=keys
            )
            f["recommendations"].append(
                "Проекция содержит подтверждённый первичный ключ одной таблицы; рассмотрите проверку варианта без DISTINCT и сравните планы."
            )
    if select.args.get("joins"):
        f["evidence"].append("Ключ одной стороны не доказывает уникальность результата JOIN.")
        f["recommendations"].append(
            "Если нужны только строки одной стороны с наличием совпадения, проверьте вариант EXISTS с сохранением кратности."
        )
    return f


# Проверяет операцию distinct в каждой подготовленной области SELECT.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        if scope.expression.args.get("distinct") is not None:
            data = check_distinct(
                scope.expression,
                scope.scope_id,
                scope.simple,
                context.pipeline,
                context.metadata,
                context.cte_names,
            )
            if data is not None:
                findings.append(Finding(data, (scope.index, 0, 0)))
    return findings
