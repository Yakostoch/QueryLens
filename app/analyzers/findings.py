"""Результаты правил и создание диагностических записей."""

from dataclasses import dataclass
from typing import Any

from app.analyzers.sql_structure import expression_sql


@dataclass(frozen=True, slots=True)
class Finding:
    data: dict[str, Any]
    order: tuple[int, ...] = ()


# Создаёт результат проверки с указанием причины нехватки данных.
def unbound_access_finding(rule, match, reason):
    return {
        "rule_id": rule,
        "expression": match["expression"],
        "scope_id": match.get("scope_id"),
        "binding_status": "unknown",
        "reason": reason,
        "predicate_plan_roles": [],
        "plan_evidence": [],
        "index_candidates": [],
        "risk_assessment": "insufficient_data",
        "recommendations": [],
        "slowdown_confirmed": False,
    }


# Создаёт результат проверки объёма данных для SQL-выражения.
def volume_finding(rule, expression, scope_id):
    return dict(
        rule_id=rule,
        expression=expression,
        scope_id=scope_id,
        status="insufficient_data",
        evidence=[],
        recommendations=[],
        slowdown_confirmed=False,
    )


# Создаёт результат проверки предиката с исходным статусом нехватки данных.
def predicate_finding(rule, node, sid):
    return dict(
        rule_id=rule,
        scope_id=sid,
        expression=node.sql(dialect="postgres"),
        status="insufficient_data",
        evidence=[],
        recommendations=[],
        candidate_sql=None,
        candidate_requires_review=True,
        slowdown_confirmed=False,
    )


# Создаёт диагностическую находку для SQL-операции.
def operation_finding(rule, node, sid):
    return dict(
        rule_id=rule,
        scope_id=sid,
        expression=expression_sql(node),
        status="insufficient_data",
        evidence=[],
        recommendations=[],
        plan_mapping_status="unknown",
        plan_nodes=[],
        candidate_sql=None,
        slowdown_confirmed=False,
    )
