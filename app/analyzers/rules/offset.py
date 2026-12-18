"""Реализация правила offset."""

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, volume_finding
from app.analyzers.plan_binding import plan_children, plan_metrics
from app.analyzers.source_binding import order_uniqueness
from app.analyzers.sql_structure import nonnegative_integer


# AP08: оценивает пропускаемый префикс по OFFSET/LIMIT и проверяет порядок для пагинации.
def check_offset(select, sid, is_root, metadata, cte_names, plan):
    offset = select.args["offset"]
    value = nonnegative_integer(offset.expression)
    limit = select.args.get("limit")
    limit_value = nonnegative_integer(limit.expression) if limit else None
    f = volume_finding("AP08", offset.sql(dialect="postgres"), sid)
    f.update(
        offset_value=value,
        limit_value=limit_value,
        limit_status=(
            "absent" if limit is None else "known" if limit_value is not None else "unknown"
        ),
        offset_to_limit_ratio=value / limit_value if value is not None and limit_value else None,
        requested_prefix_rows=None,
        order_by_keys=(
            [x.sql(dialect="postgres") for x in select.args["order"].expressions]
            if select.args.get("order")
            else []
        ),
        order_uniqueness=order_uniqueness(select, sid, metadata, cte_names),
        cursor_available=False,
        node_metrics=None,
        limit_child_rows=None,
    )
    if is_root and plan["nodes"][0]["node_type"] == "Limit":
        node = plan["nodes"][0]
        children = plan_children(node, plan["nodes"])
        f["node_metrics"] = plan_metrics(node)
        f["limit_child_rows"] = children[0].get("plan_rows") if len(children) == 1 else None
    if limit_value == 0:
        f.update(status="no_input_required_for_limit_zero", requested_prefix_rows=0)
        return f
    if value is None:
        f["evidence"].append("Неизвестно значение OFFSET; глубину пропускания определить нельзя.")
        return f
    if value == 0:
        f["status"] = "no_rows_skipped"
        return f
    f["status"] = "offset_work_present"
    if limit_value is not None:
        f["requested_prefix_rows"] = value + limit_value
    f["evidence"].append(
        f"OFFSET задаёт пропускание до {value} строк результирующего потока, если они существуют; это не число прочитанных строк таблицы."
    )
    if f["limit_child_rows"] is not None:
        f["evidence"].append(
            "Plan Rows дочернего узла — оценка его полного выхода, не фактически потреблённых строк."
        )
    f["recommendations"].append(
        "Для глубоких последовательных страниц рассмотрите курсор при стабильном уникальном порядке; нужны требования навигации и значения курсора."
    )
    if not f["order_by_keys"]:
        f["recommendations"].append("Если нужны стабильные страницы, задайте подходящий ORDER BY.")
    return f


# Проверяет OFFSET в SELECT и отдельно сохраняет ограничения операций над наборами.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        if scope.expression.args.get("offset") is not None:
            data = check_offset(
                scope.expression,
                scope.scope_id,
                scope.is_root,
                context.metadata,
                context.cte_names,
                context.plan,
            )
            findings.append(Finding(data, (scope.index, 1, 0)))
    for index, offset in enumerate(context.syntax["features"]["offsets"]):
        if offset.get("scope_id") is None:
            data = volume_finding("AP08", offset["expression"], None)
            data["evidence"].append(
                "OFFSET операции над наборами пока не сопоставлен с конкретным узлом; показатели корня не подставлены."
            )
            findings.append(Finding(data, (len(context.scopes), 0, index)))
    return findings


# Выбирает OFFSET с положительным либо неизвестным числом пропускаемых строк.
def candidates(syntax):
    return [
        item
        for item in syntax["features"]["offsets"]
        if item["offset_value"] is None or item["offset_value"] > 0
    ], False
