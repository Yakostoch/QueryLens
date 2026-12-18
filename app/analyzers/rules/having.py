"""Реализация правила having."""

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.expression_matching import canonical_expression
from app.analyzers.findings import Finding, operation_finding
from app.analyzers.plan_binding import attach_plan_evidence, match_predicate_to_plan
from app.analyzers.source_binding import resolve_predicate_source
from app.analyzers.sql_structure import expression_sql, split_conjunctions, unwrap_parentheses


# AP09: разделяет условия HAVING по зависимости от агрегата и месту фильтрации в плане.
def check_having(select, sid, simple, nodes, metadata, plan):
    f = operation_finding("AP09", select.args["having"], sid)
    f.update(
        grouping_keys=[
            expression_sql(x) for x in (select.args.get("group") or exp.Group()).expressions
        ],
        predicates=[],
        safe_to_pushdown=None,
    )
    if not simple:
        return f
    group = select.args.get("group")
    ordinary = (
        group is not None
        and bool(group.expressions)
        and all(isinstance(x, exp.Column) for x in group.expressions)
    )
    ordinary = ordinary and not any(
        group.args.get(k) for k in ("grouping_sets", "rollup", "cube", "all")
    )
    for predicate in split_conjunctions(select.args["having"].this):
        predicate = unwrap_parentheses(predicate)
        item = dict(
            expression=expression_sql(predicate),
            safe_to_pushdown=None,
            predicate_plan_location="unknown",
            plan_roles=[],
        )
        if (
            isinstance(predicate, exp.EQ)
            and isinstance(predicate.this, exp.Column)
            and isinstance(predicate.expression, exp.Literal)
            and ordinary
        ):
            context, _ = resolve_predicate_source(select, metadata, plan["nodes"], predicate)
            if context:
                table, scan, fields, aliases = context

                key = canonical_expression(predicate.this, fields, aliases)
                if any(
                    isinstance(x, exp.Column)
                    and (not x.table or x.table in aliases)
                    and x.name in fields
                    and canonical_expression(x, fields, aliases) == key
                    for x in group.expressions
                ) and fields.get(predicate.this.name) in {
                    "integer",
                    "bigint",
                    "smallint",
                    "text",
                    "uuid",
                    "boolean",
                    "date",
                }:
                    item["safe_to_pushdown"] = True
                    early = match_predicate_to_plan(predicate, scan, plan["nodes"], fields, aliases)
                    late = []
                    for n in nodes:
                        if n["node_type"] in {"Aggregate", "Group"} and n.get("conditions", {}).get(
                            "Filter"
                        ):
                            late.extend(match_predicate_to_plan(predicate, n, [], fields, aliases))
                    item["plan_roles"] = early + late
                    item["predicate_plan_location"] = (
                        "both"
                        if early and late
                        else (
                            "before_aggregation"
                            if early
                            else "after_aggregation" if late else "unknown"
                        )
                    )
        item["depends_on_aggregate"] = any(isinstance(x, exp.AggFunc) for x in predicate.walk())
        if item["depends_on_aggregate"]:
            item["safe_to_pushdown"] = False
        # Наличие фильтра группы ещё не означает возможность переноса в WHERE.
        context, _ = resolve_predicate_source(select, metadata, plan["nodes"], predicate)
        if context or not list(predicate.find_all(exp.Column)):
            fields = context[2] if context else {}
            aliases = context[3] if context else set()
            late = []
            for n in nodes:
                if n["node_type"] in {"Aggregate", "Group"} and n.get("conditions", {}).get(
                    "Filter"
                ):
                    late.extend(match_predicate_to_plan(predicate, n, [], fields, aliases))
            early = [
                r
                for r in item["plan_roles"]
                if not any(
                    r["path"] == n["path"]
                    for n in nodes
                    if n["node_type"] in {"Aggregate", "Group"}
                )
            ]
            item["plan_roles"] = early + late
            item["predicate_plan_location"] = (
                "both"
                if early and late
                else "before_aggregation" if early else "after_aggregation" if late else "unknown"
            )
        f["predicates"].append(item)
    if f["predicates"] and all(x["safe_to_pushdown"] is True for x in f["predicates"]):
        f["safe_to_pushdown"] = True
    f["status"] = "having_predicates_checked"
    attach_plan_evidence(f, [n for n in nodes if n["node_type"] in {"Aggregate", "Group"}], nodes)
    f["recommendations"].append(
        "Условия по агрегатам оставьте в HAVING. Для безопасного фильтра ключа проверьте, не применил ли PostgreSQL ранний отбор уже; перенос OR и особых группировок требует отдельной проверки."
    )
    return f


# Проверяет операцию having в каждой подготовленной области SELECT.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for scope in context.scopes:
        if scope.expression.args.get("having") is not None:
            data = check_having(
                scope.expression,
                scope.scope_id,
                scope.simple,
                context.pipeline,
                context.metadata,
                context.plan,
            )
            if data is not None:
                findings.append(Finding(data, (scope.index, 2, 0)))
    return findings
