"""Реализация правила join."""

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, operation_finding
from app.analyzers.plan_binding import pipeline_children, plan_metrics
from app.analyzers.sql_structure import expression_sql


# AP15: сопоставляет соединения SQL с узлами JOIN, их входами и оценкой кратности.
def check_joins(select, sid, simple, nodes):
    f = operation_finding("AP15", select, sid)
    f["expression"] = "; ".join(expression_sql(j) for j in select.args["joins"])
    f.update(join_nodes=[], logical_join_mapping="unknown")
    if not simple:
        return f
    selected = [n for n in nodes if n["node_type"] in {"Nested Loop", "Hash Join", "Merge Join"}]
    f["status"] = "join_plan_observed" if selected else "join_node_not_observed"
    f["logical_join_mapping"] = (
        "single_join_scope"
        if len(select.args["joins"]) == 1 and len(selected) == 1
        else "query_level_only"
    )
    for n in selected:
        children = pipeline_children(n, nodes)
        item = dict(
            **plan_metrics(n),
            join_type=n.get("join_type"),
            conditions=n["conditions"],
            input_nodes=[plan_metrics(c) for c in children],
            estimated_fanout=None,
            inner_index_conditions=[],
        )
        if len(children) == 2:
            outer, inner = children
            if (
                n.get("join_type") in {"Inner", "Left"}
                and outer.get("plan_rows")
                and n.get("plan_rows") is not None
            ):
                item["estimated_fanout"] = n["plan_rows"] / outer["plan_rows"]
            subtree = [
                v
                for v in nodes
                if v["path"] == inner["path"] or v["path"].startswith(inner["path"] + ".Plans[")
            ]
            item["inner_index_conditions"] = [
                dict(
                    path=v["path"],
                    index_name=v["index_name"],
                    condition=v["conditions"]["Index Cond"],
                )
                for v in subtree
                if v.get("index_name") and v.get("conditions", {}).get("Index Cond")
            ]
        f["join_nodes"].append(item)
    f["plan_mapping_status"] = "query_level_observation"
    f["evidence"].append(
        "Алгоритм JOIN и высокая кратность не доказывают ошибку. Внутренний Index Cond может содержать связь даже без Join Filter."
    )
    f["recommendations"].append(
        "Проверьте требуемую кратность, полноту ключа и входы соединения. Ошибки оценки, повторные обращения и затраты на диск проверяются измерением; перенос условий OUTER JOIN требует сохранения смысла."
    )
    return f


# Проверяет операцию join в каждой подготовленной области SELECT.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        if bool(scope.expression.args.get("joins")):
            data = check_joins(scope.expression, scope.scope_id, scope.simple, context.pipeline)
            if data is not None:
                findings.append(Finding(data, (scope.index, 4, 0)))
    return findings
