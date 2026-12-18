"""Совместимый вход для группы проверок access_analysis."""

from app.analyzers.context import AnalysisContext
from app.analyzers.runner import run_rule_group


# Выполняет правила группы на общем контексте с прежним форматом результата.
def analyze_access(sql, syntax, plan, sources):
    context = AnalysisContext.from_sql(sql, plan, sources, syntax=syntax, consumer_context=None)
    return run_rule_group(context, "access_analysis")
