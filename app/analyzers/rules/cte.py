"""Реализация правила cte."""

from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.scope import Scope, traverse_scope

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, operation_finding
from app.analyzers.plan_binding import plan_metrics


# AP13: сопоставляет производителя CTE и его потребителей с узлами плана.
def check_cte(cte, tree, nodes, sid=None):
    f = operation_finding("AP13", cte, sid)
    name = cte.alias_or_name
    recursive = bool(cte.parent.args.get("recursive"))
    f.update(
        cte_name=name,
        cte_materialization_hint=cte.args.get("materialized"),
        cte_kind="recursive" if recursive else "select",
        cte_reference_count=None,
        cte_inline_eligibility="unknown",
        cte_scan_nodes=[],
        producer_mapping_status="unknown",
    )
    same = [c for c in tree.find_all(exp.CTE) if c.alias_or_name == name]
    if len(same) != 1:
        f["evidence"].append("Имя CTE повторяется в областях; сопоставление по имени неоднозначно.")
        return f
    try:
        f["cte_reference_count"] = sum(
            isinstance(source, Scope) and source.expression is cte.this
            for scope in traverse_scope(tree)
            for _, source in scope.selected_sources.values()
        )
    except (SqlglotError, ValueError, KeyError):
        pass
    scans = [n for n in nodes if n.get("cte_name") == name and n["node_type"] == "CTE Scan"]
    producers = [n for n in nodes if n.get("subplan_name") == "CTE " + name]
    f["cte_scan_nodes"] = [dict(**plan_metrics(n), conditions=n["conditions"]) for n in scans]
    if len(producers) == 1:
        f.update(
            status="cte_producer_observed",
            producer_mapping_status="matched_by_unique_name",
            producer_node=plan_metrics(producers[0]),
            plan_mapping_status="matched_by_unique_name",
        )
    else:
        f["status"] = "cte_scan_observed" if scans else "no_explicit_cte_nodes"
    if recursive:
        f["status"] = "recursive_cte_requires_separate_analysis"
        f["cte_inline_eligibility"] = "ineligible"
    f["evidence"].append(
        "Отсутствие CTE Scan не доказывает встраивание: источник может быть не использован или упрощён. Materialize сам по себе не является CTE."
    )
    f["recommendations"].append(
        "Сопоставьте производителя и фильтры всех потребителей. MATERIALIZED/NOT MATERIALIZED меняют объём повторной работы; свойства функций и версия требуют проверки. Внешний фильтр не переносится автоматически."
    )
    return f


# Проверяет производителей CTE после операций SELECT в прежнем порядке диагностики.
def analyze(context: AnalysisContext) -> list[Finding]:
    return [
        Finding(
            check_cte(
                cte, context.tree, context.plan["nodes"], context.select_ids.get(id(cte.this))
            ),
            (len(context.scopes) + 1, 0, index),
        )
        for index, cte in enumerate(context.tree.find_all(exp.CTE))
    ]
