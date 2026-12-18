"""Текстовое представление дерева диагностических проверок."""


# Преобразует дерево диагностики в текст с порядком проверок.
def format_diagnostic_tree(tree):
    lines = [
        "ДЕРЕВО ДИАГНОСТИКИ И ПОРЯДОК ПРОВЕРКИ",
        "Приоритет — порядок проверки гипотез, а не доказанная причина или тяжесть замедления.",
    ]
    if tree["measurement_status"] == "measured":
        lines.append(
            f"Время этого запуска, мс: {tree['execution_time_ms']}; целевое время ответа не задано."
        )
    else:
        lines.append("Измеренного времени нет; используются оценки плана и доступные метаданные.")
    for group in tree["root"]["children"]:
        active = [r for r in group["children"] if r["state"] != "not_detected"]
        if not active:
            continue
        lines.append(group["label"] + ":")
        for rule in active:
            lines.append(f"  {rule['rule_id']} · {rule['label']}: {rule['state_label']}")
            for check in rule["children"]:
                lines.append("    " + check["label"] + " → " + check["state_label"])
            if rule.get("scope_limitation"):
                lines.append("    " + rule["scope_limitation"])
    for fact in tree["measured_observations"]:
        lines.append("Измеренный факт: " + fact["label"] + " · " + str(fact["plan_path"]))
    if tree["recommended_checks"]:
        lines.append("Что проверить дальше:")
        for action in tree["recommended_checks"]:
            lines.append(
                f"  Приоритет {action['priority']} · {action.get('rule_id') or 'Измерение'}: {action['text']}"
            )
    else:
        lines.append(
            "Конкретных кандидатов изменения по доступным доказательствам не сформировано; это не гарантия отсутствия проблем."
        )
    lines.append(
        "Подробные доказательства и JSON-ссылки сохранены в diagnostic_tree. Причинная связь с замедлением не установлена."
    )
    return lines
