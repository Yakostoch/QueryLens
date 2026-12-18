"""Совместимый вход для группы проверок volume_analysis."""

from app.analyzers.context import AnalysisContext
from app.analyzers.runner import run_rule_group


# Выполняет правила группы на общем контексте с прежним форматом результата.
def analyze_volume(sql, syntax, plan, sources, consumer_context=None):
    context = AnalysisContext.from_sql(
        sql, plan, sources, syntax=syntax, consumer_context=consumer_context
    )
    return run_rule_group(context, "volume_analysis")
