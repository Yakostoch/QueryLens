"""Единый реестр обработчиков, направлений и требований диагностических правил."""

from collections.abc import Callable
from dataclasses import dataclass

from app.analyzers.context import AnalysisContext
from app.analyzers.findings import Finding
from app.analyzers.rules import (
    cartesian_join,
    count_exists,
    cte,
    distinct,
    having,
    join,
    leading_wildcard,
    n_plus_one,
    not_in,
    offset,
    or_predicate,
    select_star,
    sort,
    where_expression,
    window,
)


@dataclass(frozen=True, slots=True)
class RuleSpec:
    number: int
    group: str
    feature: str | None
    name: str
    required: str
    block: str | None
    analyze: Callable[[AnalysisContext], list[Finding]] | None
    candidates: Callable[[dict], tuple[list, bool]] | None = None

    # Возвращает стабильный идентификатор диагностического правила.
    @property
    def rule_id(self):
        return f"AP{self.number:02}"


RULES = (
    RuleSpec(
        1,
        "volume",
        "select_stars",
        "SELECT *",
        "required_columns",
        "volume_analysis",
        select_star.analyze,
    ),
    RuleSpec(
        2,
        "access",
        "where_expressions",
        "Выражение над столбцом WHERE",
        "predicate_to_plan_binding",
        "access_analysis",
        where_expression.analyze,
    ),
    RuleSpec(
        3,
        "access",
        "pattern_predicates",
        "Начальный % в LIKE/ILIKE",
        "index_applicability",
        "access_analysis",
        leading_wildcard.analyze,
        leading_wildcard.candidates,
    ),
    RuleSpec(
        4,
        "access",
        "or_groups",
        "Условия OR",
        "predicate_to_plan_binding",
        "predicate_analysis",
        or_predicate.analyze,
        or_predicate.candidates,
    ),
    RuleSpec(
        5,
        "subqueries",
        "not_in_subqueries",
        "NOT IN с подзапросом",
        "nullability_and_plan",
        "predicate_analysis",
        not_in.analyze,
    ),
    RuleSpec(
        6,
        "multiplicity",
        "distinct",
        "DISTINCT",
        "uniqueness_and_required_semantics",
        "operation_analysis",
        distinct.analyze,
    ),
    RuleSpec(
        7,
        "sorting",
        "orders",
        "Сортировка",
        "sort_node_binding",
        "operation_analysis",
        sort.analyze,
        sort.candidates,
    ),
    RuleSpec(
        8,
        "volume",
        "offsets",
        "OFFSET",
        "pagination_contract",
        "volume_analysis",
        offset.analyze,
        offset.candidates,
    ),
    RuleSpec(
        9,
        "sorting",
        "having",
        "HAVING",
        "aggregation_semantics_and_pushdown",
        "operation_analysis",
        having.analyze,
    ),
    RuleSpec(
        10,
        "application",
        None,
        "N+1",
        "application_operation_trace",
        None,
        None,
        n_plus_one.candidates,
    ),
    RuleSpec(
        11,
        "volume",
        "counts",
        "COUNT для существования",
        "consumer_needs_boolean",
        "volume_analysis",
        count_exists.analyze,
        count_exists.candidates,
    ),
    RuleSpec(
        12,
        "multiplicity",
        "joins",
        "Декартово произведение",
        "join_keys_and_expected_cardinality",
        None,
        None,
        cartesian_join.candidates,
    ),
    RuleSpec(
        13, "subqueries", "ctes", "CTE", "cte_plan_binding", "operation_analysis", cte.analyze
    ),
    RuleSpec(
        14,
        "sorting",
        "windows",
        "Оконные функции",
        "window_plan_binding",
        "operation_analysis",
        window.analyze,
    ),
    RuleSpec(
        15,
        "multiplicity",
        "joins",
        "JOIN: проверка эффективности",
        "join_plan_binding",
        "operation_analysis",
        join.analyze,
    ),
)
