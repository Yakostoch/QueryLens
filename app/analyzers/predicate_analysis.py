"""Совместимый вход для группы проверок predicate_analysis."""

from app.analyzers.context import AnalysisContext
from app.analyzers.runner import run_rule_group


# Выполняет правила группы на общем контексте с прежним форматом результата.
def analyze_predicates(sql, syntax, plan, sources):
    context = AnalysisContext.from_sql(sql, plan, sources, syntax=syntax, consumer_context=None)
    return run_rule_group(context, "predicate_analysis")
