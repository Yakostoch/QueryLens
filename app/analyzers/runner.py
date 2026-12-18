"""Запуск независимых правил на общем контексте с сохранением формата диагностики."""

from app.analyzers.context import AnalysisContext
from app.analyzers.diagnostic_router import route_candidates
from app.analyzers.limitations import LIMITATIONS
from app.analyzers.registry import RULES


# Выполняет выбранные группы правил и собирает диагностику в стабильном порядке.
def run_analysis(context: AnalysisContext, *, groups=None, cancellation=None) -> dict:
    selected = tuple(LIMITATIONS) if groups is None else tuple(groups)
    if any(group not in LIMITATIONS for group in selected):
        raise ValueError("Unknown diagnostic group")
    findings = {group: [] for group in selected}
    if cancellation:
        cancellation.check()
    result = {"triage": route_candidates(context.syntax)}
    for spec in RULES:
        if spec.block not in findings or spec.analyze is None:
            continue
        if cancellation:
            cancellation.check()
        produced = spec.analyze(context)
        if any(finding.data.get("rule_id") != spec.rule_id for finding in produced):
            raise ValueError(f"Unexpected finding returned by {spec.rule_id}")
        findings[spec.block].extend(produced)
    if cancellation:
        cancellation.check()
    for block, items in findings.items():
        result[block] = {
            "schema_version": 1,
            "findings": [finding.data for finding in sorted(items, key=lambda item: item.order)],
        }
        if block != "access_analysis" or context.sources.get("metadata", {}).get("status") == "ok":
            result[block]["limitations"] = list(LIMITATIONS[block])
    return result


# Возвращает одну группу для совместимости с прежними функциями анализаторов.
def run_rule_group(context: AnalysisContext, group: str) -> dict:
    return run_analysis(context, groups=(group,))[group]
