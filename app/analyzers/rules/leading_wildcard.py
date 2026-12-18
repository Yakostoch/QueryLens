"""Проверка leading_wildcard."""

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding
from app.analyzers.rules._access import check_access


# Проверяет условия доступа AP03 на общем контексте.
def analyze(context: AnalysisContext) -> list[Finding]:
    return [
        Finding(data, (1, index))
        for index, data in enumerate(check_access(context, "AP03")["findings"])
    ]


# Выбирает LIKE/ILIKE с начальным подстановочным символом и отмечает неизвестные шаблоны.
def candidates(syntax):
    matches = [
        item
        for item in syntax["features"]["pattern_predicates"]
        if item.get("clause") in {"where", "on"}
    ]
    unknown = any(item["has_leading_wildcard"] is None for item in matches)
    return [item for item in matches if item["has_leading_wildcard"] is True], unknown
