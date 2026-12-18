"""Реализация правила window."""

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, operation_finding
from app.analyzers.plan_binding import attach_plan_evidence
from app.analyzers.sql_structure import expression_sql


# AP14: ищет проходы WindowAgg и проверяет возможность привязать их к окнам SQL.
def check_windows(select, sid, simple, nodes):
    windows = [
        x
        for x in select.find_all(exp.Window)
        if x.find_ancestor(exp.Select) is select and x not in (select.args.get("windows") or [])
    ]
    if not windows:
        return None
    f = operation_finding("AP14", windows[0], sid)
    f.update(
        window_specs=[
            dict(
                expression=expression_sql(w),
                partition_by=[expression_sql(x) for x in w.args.get("partition_by") or []],
                order_by=expression_sql(w.args.get("order")),
                frame=expression_sql(w.args.get("spec")),
                named_window=w.args.get("alias").name if w.args.get("alias") else None,
                frame_default_unresolved=w.args.get("spec") is None,
            )
            for w in windows
        ],
        window_functions=[expression_sql(w.this) for w in windows],
        filter_pushdown_safety="unknown",
        named_window_definitions=[expression_sql(x) for x in select.args.get("windows") or []],
    )
    if simple:
        selected = [n for n in nodes if n["node_type"] == "WindowAgg"]
        f["window_agg_count"] = len(selected)
        f["status"] = (
            "window_pass_observed" if len(selected) == 1 else "window_pass_mapping_unknown"
        )
        if len(selected) == 1:
            attach_plan_evidence(f, selected, nodes)
        else:
            f["candidate_window_paths"] = [n["path"] for n in selected]
        f["window_run_conditions"] = [
            dict(path=n["path"], condition=n["conditions"].get("Run Condition")) for n in selected
        ]
    f["evidence"].append(
        "Окно сохраняет строки. Run Condition не гарантирует малого входа; рамки и именованные окна необходимо учитывать по смыслу."
    )
    f["recommendations"].append(
        "Проверьте вход WindowAgg и требуемый порядок. Перенос фильтра может изменить ранги, суммы и соседние строки; ROW_NUMBER, RANK и DENSE_RANK не взаимозаменяемы."
    )
    return f


# Проверяет операцию window в каждой подготовленной области SELECT.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        if True:
            data = check_windows(scope.expression, scope.scope_id, scope.simple, context.pipeline)
            if data is not None:
                findings.append(Finding(data, (scope.index, 3, 0)))
    return findings
