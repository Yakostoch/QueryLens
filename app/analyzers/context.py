"""Подготовленные SQL, метаданные и план для совместного использования правилами."""

from dataclasses import dataclass, field

from sqlglot import exp
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers

from app.analyzers.plan_binding import main_pipeline
from app.analyzers.sql_features import extract_sql_features
from app.analyzers.sql_parser import parse_query


@dataclass(frozen=True, slots=True)
class ParsedQuery:
    sql: str
    tree: exp.Expression
    syntax: dict


@dataclass(frozen=True, slots=True)
class SelectScope:
    expression: exp.Select
    scope_id: str
    index: int
    is_root: bool
    simple: bool


# Разбирает SQL один раз и готовит признаки и нормализованное дерево для правил.
def prepare_query(sql: str, *, syntax=None) -> ParsedQuery:
    tree = parse_query(sql)
    features = extract_sql_features(sql, tree=tree) if syntax is None else syntax
    normalized = normalize_identifiers(tree.copy(), dialect="postgres")
    return ParsedQuery(sql, normalized, features)


@dataclass(slots=True)
class AnalysisContext:
    query: ParsedQuery
    plan: dict
    sources: dict
    consumer_context: dict = field(default_factory=dict)
    scopes: tuple[SelectScope, ...] = field(init=False)
    select_ids: dict[int, str] = field(init=False)
    cte_names: set[str] = field(init=False)
    pipeline: list[dict] = field(init=False)
    walk_order: dict[int, int] = field(init=False)

    # Подготавливает области SELECT, имена CTE и основной поток плана без повторного разбора.
    def __post_init__(self):
        selects = list(self.tree.find_all(exp.Select))
        self.scopes = tuple(
            SelectScope(
                select,
                f"select_{index + 1}",
                index,
                select is self.tree,
                select is self.tree and len(selects) == 1 and not self.tree.args.get("with_"),
            )
            for index, select in enumerate(selects)
        )
        self.select_ids = {id(scope.expression): scope.scope_id for scope in self.scopes}
        self.cte_names = {cte.alias_or_name for cte in self.tree.find_all(exp.CTE)}
        self.pipeline = main_pipeline(self.plan["nodes"])
        self.walk_order = {id(node): index for index, node in enumerate(self.tree.walk())}

    # Возвращает общее нормализованное дерево, используемое правилами только для чтения.
    @property
    def tree(self):
        return self.query.tree

    # Возвращает исходные синтаксические признаки запроса.
    @property
    def syntax(self):
        return self.query.syntax

    # Возвращает доступные метаданные, сохраняя статус источника отдельно в sources.
    @property
    def metadata(self):
        source = self.sources.get("metadata", {})
        return (source.get("data") or {}) if source.get("status") == "ok" else {}

    # Создаёт контекст для прежних точек входа анализаторов.
    @classmethod
    def from_sql(cls, sql, plan, sources, *, syntax=None, consumer_context=None):
        return cls(
            prepare_query(sql, syntax=syntax),
            plan,
            sources,
            consumer_context if isinstance(consumer_context, dict) else {},
        )
