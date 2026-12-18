"""Анализ SQL, плана и метаданных связанных объектов."""

from datetime import datetime, timezone
from uuid import uuid4

from app.analyzers.context import AnalysisContext, prepare_query
from app.analyzers.diagnostic_tree import build_diagnostic_tree
from app.analyzers.plan_features import extract_plan_features
from app.analyzers.runner import run_analysis
from app.analyzers.runtime_analysis import analyze_runtime
from app.collectors.explain import collect_explain
from app.models.analysis_result import AnalysisResult
from app.services.analysis_context import collect_analysis_context
from app.services.database_service import DatabaseService


class AnalysisService:
    # Настраивает сервис подключения для анализа SQL.
    def __init__(self, database_service=None):
        self.database_service = (
            database_service if database_service is not None else DatabaseService()
        )

    # Собирает SQL-признаки, план и контекст, возвращает структурированный результат.
    def analyze(
        self,
        sql,
        parameters,
        context="Запрос",
        *,
        consumer_context=None,
        analyze=False,
        timeout_ms=5000,
        cancellation=None,
    ) -> AnalysisResult:
        query = prepare_query(sql)
        syntax = query.syntax
        # Сохраняем требования к результату, повлиявшие на рекомендацию.
        raw_consumer = consumer_context if isinstance(consumer_context, dict) else {}
        consumer_context = {}
        if isinstance(raw_consumer.get("all_output_columns_required"), bool):
            consumer_context["all_output_columns_required"] = raw_consumer[
                "all_output_columns_required"
            ]
        if isinstance(raw_consumer.get("required_columns"), list) and all(
            isinstance(c, str) for c in raw_consumer["required_columns"]
        ):
            consumer_context["required_columns"] = list(raw_consumer["required_columns"])
        if raw_consumer.get("count_usage") in ("exact_count", "existence_only"):
            consumer_context["count_usage"] = raw_consumer["count_usage"]
        started = datetime.now(timezone.utc).isoformat()
        if cancellation:
            cancellation.check()
        with self.database_service.connect(parameters) as connection:
            try:
                if cancellation:
                    cancellation.bind(connection)
                explain = collect_explain(connection, sql, analyze=analyze, timeout_ms=timeout_ms)
                if cancellation:
                    cancellation.check()
                plan = extract_plan_features(explain["plan"])
                sources = collect_analysis_context(connection, sql, plan)
                if cancellation:
                    cancellation.check()
            finally:
                if cancellation:
                    cancellation.unbind()
        runtime = analyze_runtime(plan, measured=analyze)
        analysis_context = AnalysisContext(query, plan, sources, consumer_context)
        diagnostics = run_analysis(analysis_context, cancellation=cancellation)
        payload = {
            "schema_version": 2,
            "analysis_id": uuid4().hex,
            "started_at": started,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "mode": "explain_analyze" if analyze else "explain_without_analyze",
            "sql": sql,
            "consumer_context": consumer_context,
            "runtime_analysis": runtime,
            "sql_features": syntax,
            "plan_summary": plan["summary"],
            "plan_features": plan,
            "explain": explain,
            "sources": sources,
            "triage": diagnostics["triage"],
            "access_analysis": diagnostics["access_analysis"],
            "volume_analysis": diagnostics["volume_analysis"],
            "predicate_analysis": diagnostics["predicate_analysis"],
            "operation_analysis": diagnostics["operation_analysis"],
        }
        payload["diagnostic_tree"] = build_diagnostic_tree(payload)
        return AnalysisResult(payload=payload, context=context)
