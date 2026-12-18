"""Выбор проверок по синтаксису и требованиям единого реестра."""

from app.analyzers.registry import RULES

REGISTRY = tuple(
    (rule.number, rule.group, rule.feature, rule.name, rule.required) for rule in RULES
)


# Возвращает кандидатов и недостающие данные через обработчики конкретных правил.
def route_candidates(sql_features):
    findings = []
    for rule in RULES:
        if rule.candidates is not None:
            matches, unknown = rule.candidates(sql_features)
        else:
            matches = sql_features["features"].get(rule.feature, []) if rule.feature else []
            unknown = False
        status = (
            "insufficient_data"
            if unknown and not matches
            else "candidate" if matches else "no_syntax_candidate"
        )
        findings.append(
            {
                "rule_id": rule.rule_id,
                "group": rule.group,
                "name": rule.name,
                "status": status,
                "syntax_matches": matches,
                "cause_assessment": "not_evaluated",
                "missing_evidence": [rule.required] if status != "no_syntax_candidate" else [],
                "recommendation_status": "not_generated",
            }
        )
    return {
        "schema_version": 1,
        "mode": "syntax_triage",
        "findings": findings,
        "limitations": [
            "Маршрутизация по синтаксису; применимость индексов, связь с планом и причина пока не установлены.",
            "no_syntax_candidate не доказывает отсутствие проблемы; поддерживаемый синтаксис ограничен.",
        ],
    }
