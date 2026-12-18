"""Реализация правила select_star."""

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding, volume_finding
from app.analyzers.plan_binding import plan_metrics
from app.analyzers.source_binding import resolve_table
from app.analyzers.sql_structure import query_sources


# AP01: раскрывает SELECT * по каталогу и сопоставляет проекцию с нужными потребителю полями.
def check_projection(select, target, sid, is_root, metadata, cte_names, plan, consumer):
    f = volume_finding("AP01", target.sql(dialect="postgres"), sid)
    f.update(
        star_scope="root" if is_root else "nested",
        expanded_columns_count=None,
        expanded_columns=[],
        required_columns_status="unknown",
        excess_columns=None,
        node_metrics=plan_metrics(plan["nodes"][0]) if is_root else None,
        plan_output_expressions=plan["nodes"][0].get("output") if is_root else None,
    )
    qualifier = target.table if isinstance(target, exp.Column) else None
    sources = query_sources(select)
    relevant = [s for s in sources if not qualifier or s.alias_or_name == qualifier]
    using_star = not qualifier and any(
        j.args.get("using") or j.args.get("method") == "NATURAL"
        for j in select.args.get("joins", [])
    )
    expanded = []
    complete = bool(relevant) and not using_star
    for source in relevant:
        table = resolve_table(source, sid, metadata, cte_names)
        if table is None or "all_fields" not in table:
            complete = False
            continue
        expanded.extend(
            dict(
                schema=table["schema"],
                table=table["name"],
                alias=source.alias_or_name,
                name=column["name"],
                type=column["type"],
            )
            for column in table["all_fields"]
        )
    if complete:
        f.update(expanded_columns_count=len(expanded), expanded_columns=expanded)
    f["star_expansion_status"] = "resolved" if complete else "requires_source_lineage"
    f["star_targets"] = [s.alias_or_name for s in relevant]
    if not complete:
        f["evidence"].append(
            "Для точного раскрытия звёздочки нужны сведения о выходе источника или объединении столбцов USING/NATURAL."
        )
    if not is_root:
        f.update(status="nested_projection_requires_plan_mapping")
        f["evidence"].append(
            "Звёздочка вложенного SELECT может быть сокращена оптимизатором; показатели корня ей не приписаны."
        )
        return f
    f["status"] = "consumer_requirements_unknown"
    f["evidence"].append("Наличие звёздочки и оценка ширины не доказывают избыточность результата.")
    if consumer.get("all_output_columns_required") is True:
        f.update(status="all_columns_required", required_columns_status="explicit_all")
        return f
    requested = consumer.get("required_columns")
    if requested is not None:
        simple = (
            complete and len(select.expressions) == 1 and len(relevant) == 1 and len(sources) == 1
        )
        names = [c["name"] for c in expanded]
        valid = (
            isinstance(requested, list)
            and bool(requested)
            and all(isinstance(c, str) for c in requested)
        )
        if simple and valid and set(requested) <= set(names):
            excess = [c for c in names if c not in requested]
            f.update(
                status="potential_excess_output" if excess else "all_columns_required",
                required_columns_status="explicit_subset",
                excess_columns=excess,
            )
            if excess:
                f["recommendations"].append(
                    "По явно заданному контракту перечислите нужные поля; ускорение требует отдельного сравнения."
                )
            return f
        f["required_columns_status"] = "not_validated_for_this_projection"
    f["recommendations"].append(
        "Уточните, нужны ли потребителю все поля; без этого исправленный список SELECT не определяется."
    )
    return f


# Проверяет все звёздочные проекции в подготовленных областях SELECT.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        for index, projection in enumerate(scope.expression.expressions):
            target = projection.this if isinstance(projection, exp.Alias) else projection
            if (
                isinstance(target, exp.Star)
                or isinstance(target, exp.Column)
                and isinstance(target.this, exp.Star)
            ):
                data = check_projection(
                    scope.expression,
                    target,
                    scope.scope_id,
                    scope.is_root,
                    context.metadata,
                    context.cte_names,
                    context.plan,
                    context.consumer_context,
                )
                findings.append(Finding(data, (scope.index, 0, index)))
    return findings
