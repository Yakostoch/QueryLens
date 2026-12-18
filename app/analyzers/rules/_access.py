"""Общая логика проверки доступа для AP02 и AP03."""

from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.analyzers.expression_matching import same_expression
from app.analyzers.findings import unbound_access_finding
from app.analyzers.index_binding import base_column_indexes, index_candidates
from app.analyzers.plan_binding import match_predicate_to_plan
from app.analyzers.source_binding import resolve_predicate_source
from app.analyzers.sql_parser import parse_expression
from app.analyzers.sql_structure import COMPARISON_TYPES as COMPARISONS
from app.analyzers.sql_structure import split_conjunctions


# AP02: связывает выражение над столбцом в WHERE с условием сканирования и индексами.
# AP03: проверяет начальный % в LIKE/ILIKE, роль условия в плане и триграммные индексы.
def check_access(ctx, rule_id):
    """Собирает признаки для проверки условий доступа."""
    syntax, plan, sources = ctx.syntax, ctx.plan, ctx.sources
    matches = [
        (rule_id, match)
        for match in syntax["features"][
            "where_expressions" if rule_id == "AP02" else "pattern_predicates"
        ]
        if rule_id == "AP02"
        or match.get("clause") == "where"
        and match["has_leading_wildcard"] is not False
    ]
    metadata_source = sources.get("metadata", {})
    if metadata_source.get("status") != "ok":
        return {
            "schema_version": 1,
            "findings": [unbound_access_finding(r, m, "metadata_unavailable") for r, m in matches],
        }
    tree = ctx.tree
    nodes = plan["nodes"]
    findings = []
    seen = set()
    for rule, match in matches:
        identity = (rule, match.get("scope_id"), match["expression"])
        if identity in seen:
            continue
        seen.add(identity)
        try:
            target = parse_expression(match["expression"])
            context, reason = resolve_predicate_source(tree, metadata_source["data"], nodes, target)
        except (SqlglotError, ValueError, KeyError):
            context, reason = None, "expression_or_type_not_supported"
        if context is None:
            findings.append(unbound_access_finding(rule, match, reason))
            continue
        table, scan, fields, aliases = context
        if rule == "AP03" and match["has_leading_wildcard"] is None:
            findings.append(unbound_access_finding(rule, match, "pattern_or_escape_unknown"))
            continue
        try:
            target = parse_expression(match["expression"])
            where = tree.args.get("where")
            leaves = split_conjunctions(where.this) if where else []
            if rule == "AP02":
                predicates = [
                    leaf
                    for leaf in leaves
                    if isinstance(leaf, COMPARISONS)
                    and any(
                        same_expression(x, target, fields, aliases)
                        for x in leaf.walk()
                        if isinstance(x, type(target))
                    )
                ]
            else:
                predicates = [
                    leaf
                    for leaf in leaves
                    if isinstance(leaf, (exp.Like, exp.ILike))
                    and same_expression(leaf, target, fields, aliases)
                ]
            if len(predicates) != 1:
                findings.append(
                    unbound_access_finding(
                        rule, match, "predicate_context_not_supported_or_ambiguous"
                    )
                )
                continue
            predicate = predicates[0]
            if predicate.args.get("negate"):
                findings.append(unbound_access_finding(rule, match, "negated_search_not_supported"))
                continue
            search = predicate.this
            # Обратное сравнение оставляем без переписывания.
            if not list(search.find_all(exp.Column)):
                findings.append(
                    unbound_access_finding(rule, match, "column_not_on_supported_search_side")
                )
                continue
            evidence = match_predicate_to_plan(predicate, scan, nodes, fields, aliases)
            if not evidence:
                findings.append(
                    unbound_access_finding(rule, match, "predicate_not_structurally_matched")
                )
                continue
            available, indexes = index_candidates(
                table, search, fields, aliases, evidence, trigram_search=rule == "AP03"
            )
            base_exists, base_indexes = base_column_indexes(table, search)
        except (SqlglotError, ValueError, KeyError):
            findings.append(unbound_access_finding(rule, match, "expression_or_type_not_supported"))
            continue
        rows = table["diagnostics"]["sources"]["relation"]["data"].get("estimated_rows")
        used = any(x["role"] == "Index Cond" for x in evidence)
        small = isinstance(rows, (int, float)) and rows <= 1000
        risk = (
            "predicate_index_access_observed"
            if used
            else ("small_relation_context" if small else "filter_work_requires_measurement")
        )
        recommendations = []
        if not used and not small:
            if available is None:
                recommendations.append(
                    "Получить метаданные индексов: их отсутствие не установлено."
                )
            elif rule == "AP03":
                if any(x["is_trigram"] for x in indexes):
                    recommendations.append(
                        "Проверить применимость и стоимость найденного триграммного индекса на этом выражении."
                    )
                else:
                    recommendations.append(
                        "Если поиск подстроки необходим и нагрузка это оправдывает, проверить вариант с pg_trgm на искомом выражении."
                    )
                if (
                    match.get("longest_literal_run_length") is not None
                    and match["longest_literal_run_length"] < 3
                ):
                    recommendations.append(
                        "Короткий шаблон может не дать полезных триграмм; ускорение индексом не гарантировано."
                    )
            elif indexes:
                recommendations.append(
                    "Проверить применимость найденных индексов на выражении; их наличие не гарантирует выбор планировщиком."
                )
            else:
                recommendations.append(
                    "Проверить семантически эквивалентное условие либо индекс на выражении с учётом типов, NULL и затрат записи."
                )
        findings.append(
            {
                "rule_id": rule,
                "expression": match["expression"],
                "scope_id": match.get("scope_id"),
                "predicate_expression": predicate.sql(dialect="postgres"),
                "binding_status": "matched",
                "relation": {"schema": table["schema"], "name": table["name"]},
                "predicate_plan_roles": sorted({e["role"] for e in evidence}),
                "plan_evidence": evidence,
                "node_metrics": {
                    k: scan.get(k)
                    for k in ("path", "node_type", "total_cost", "plan_rows", "plan_width")
                },
                "table_estimated_rows": rows,
                "small_relation_threshold": 1000,
                "index_metadata_status": "ok" if available else "unknown",
                "index_candidates": indexes,
                "base_column_index_exists": base_exists,
                "base_column_indexes": base_indexes,
                "risk_assessment": risk,
                "recommendations": recommendations,
                "slowdown_confirmed": False,
            }
        )
    return {
        "schema_version": 1,
        "findings": findings,
        "limitations": [
            "Поддержан один SELECT с прямыми источниками, включая JOIN, и сравнениями в AND.",
            "CTE, вложенные SELECT, OR, NOT, представления и неоднозначное сопоставление требуют дальнейшего анализа.",
            "1000 строк — эвристика контекста, не граница медленного запроса.",
            "Структурное совпадение ключа индекса не доказывает применимость; нужны оператор, типы, collation, частичный предикат и стоимость.",
            "Причина и фактическое замедление без измерения не подтверждены.",
        ],
    }
