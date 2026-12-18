"""Сравнение выражений с учётом типов и псевдонимов."""

from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.analyzers.sql_parser import parse_expression
from app.analyzers.sql_structure import split_alternatives, split_conjunctions, unwrap_parentheses

TEXT_TYPES = {"text", "character varying", "varchar"}
CHAR_TYPES = TEXT_TYPES | {"character", "char", "bpchar"}


# Возвращает имя типа в нижнем регистре без параметров длины.
def type_name(value):
    return value.split("(")[0].strip().lower() if isinstance(value, str) else ""


# Убирает скобки, известные псевдонимы и безопасные приведения к тексту.
def canonical_expression(node, fields, aliases, parent=None):
    """Убирает скобки, известные псевдонимы и безопасные приведения к тексту."""
    node = unwrap_parentheses(node)
    if isinstance(node, exp.Cast) and node.args["to"].sql().upper() == "TEXT":
        source = unwrap_parentheses(node.this)
        if isinstance(source, exp.Literal) and source.is_string:
            return canonical_expression(source, fields, aliases, parent)
        if isinstance(source, exp.Column):
            allowed = CHAR_TYPES if isinstance(parent, (exp.Lower, exp.Upper)) else TEXT_TYPES
            if type_name(fields.get(source.name, "")) in allowed:
                return canonical_expression(source, fields, aliases, parent)
    if isinstance(node, exp.Column):
        if node.table and node.table not in aliases:
            raise ValueError("Unbound qualifier")
        if node.name not in fields:
            raise ValueError("Unbound column")
        return ("column", node.name)
    args = []
    for key, value in sorted(node.args.items()):
        if value is None or value is False:
            continue
        if isinstance(value, exp.Expression):
            value = canonical_expression(value, fields, aliases, node)
        elif isinstance(value, list):
            value = tuple(
                (
                    canonical_expression(x, fields, aliases, node)
                    if isinstance(x, exp.Expression)
                    else x
                )
                for x in value
            )
        args.append((key, value))
    return (type(node).__name__, tuple(args))


# Сравнивает выражения с учётом полей, псевдонимов и приведений типов.
def same_expression(first, second, fields, aliases):
    try:
        return canonical_expression(first, fields, aliases) == canonical_expression(
            second, fields, aliases
        )
    except (ValueError, KeyError):
        return False


# Строит представление условия для сравнения независимо от порядка ветвей.
def predicate_signature(node, fields, aliases):
    node = unwrap_parentheses(node)
    if isinstance(node, (exp.And, exp.Or)):
        return (
            type(node).__name__,
            tuple(
                sorted(
                    (
                        predicate_signature(x, fields, aliases)
                        for x in split_alternatives(node, type(node))
                    ),
                    key=repr,
                )
            ),
        )
    return canonical_expression(node, fields, aliases)


# Проверяет эквивалентность представлений двух условий.
def matches_predicate(condition, target, fields, aliases):
    try:
        parsed = parse_expression(condition)
        choices = [parsed] + split_conjunctions(parsed)
        return any(
            predicate_signature(x, fields, aliases) == predicate_signature(target, fields, aliases)
            for x in choices
        )
    except (SqlglotError, ValueError, KeyError):
        return False
