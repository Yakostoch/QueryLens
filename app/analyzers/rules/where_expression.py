"""Проверка where_expression."""

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding
from app.analyzers.rules._access import check_access


# Проверяет условия доступа AP02 на общем контексте.
def analyze(context: AnalysisContext) -> list[Finding]:
    return [
        Finding(data, (0, index))
        for index, data in enumerate(check_access(context, "AP02")["findings"])
    ]
