"""Разбор и проверка SQL PostgreSQL."""

import sqlglot
from sqlglot import exp, parse_one
from sqlglot.errors import ErrorLevel, SqlglotError
from sqlglot.optimizer.normalize_identifiers import normalize_identifiers


class SQLInputError(ValueError):
    """Ошибка SQL, пригодная для показа пользователю."""


# Проверяет входной SQL и разбирает единственный допустимый запрос.
def parse_query(sql):
    if not isinstance(sql, str) or not sql.strip():
        raise SQLInputError("Введите один SELECT-запрос.")
    try:
        statements = [
            node
            for node in sqlglot.parse(sql, read="postgres", error_level=ErrorLevel.RAISE)
            if node is not None and not isinstance(node, exp.Semicolon)
        ]
    except SqlglotError as error:
        raise SQLInputError("Не удалось разобрать SQL. Проверьте синтаксис PostgreSQL.") from error
    if len(statements) != 1:
        raise SQLInputError("Выберите ровно один SELECT-запрос.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.SetOperation, exp.Subquery)):
        raise SQLInputError("На этом этапе поддерживаются SELECT и их объединения.")
    # SQL проверяет PostgreSQL; права чтения и тайм-аут задаются в соединении.
    forbidden = {
        "Insert",
        "Update",
        "Delete",
        "Merge",
        "Create",
        "Drop",
        "Alter",
        "Command",
        "Copy",
        "Into",
        "Lock",
        "Transaction",
        "Commit",
        "Rollback",
    }
    if any(type(node).__name__ in forbidden for node in tree.walk()):
        raise SQLInputError(
            "Пока поддерживается SELECT без изменения данных, INTO и блокировки строк."
        )
    return tree


# Разбирает SQL PostgreSQL и нормализует имена объектов.
def parse_expression(text):
    return normalize_identifiers(parse_one(text, read="postgres"), dialect="postgres")
