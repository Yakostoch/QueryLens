"""Обход SQL-выражений и извлечение структурных признаков."""

from sqlglot import exp

COMPARISON_TYPES = (exp.EQ, exp.NEQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Like, exp.ILike)


# Возвращает SQL PostgreSQL для заданного узла выражения.
def expression_sql(node):
    return node.sql(dialect="postgres") if node is not None else None


# Находит ближайший SELECT, которому принадлежит выражение.
def select_owner(node):
    while node is not None:
        if isinstance(node, exp.Select):
            return node
        node = node.parent
    return None


# Определяет раздел SQL, содержащий выражение.
def expression_clause(node):
    parent = node.parent
    while parent is not None:
        if isinstance(parent, exp.Where):
            return "where"
        if isinstance(parent, exp.Having):
            return "having"
        if isinstance(parent, exp.Join):
            return "on"
        if isinstance(parent, exp.Select):
            return "select"
        parent = parent.parent
    return "unknown"


# Проверяет, находится ли выражение внутри оконной функции.
def inside_window(node):
    parent = node.parent
    while parent is not None and not isinstance(parent, exp.Select):
        if isinstance(parent, exp.Window):
            return True
        parent = parent.parent
    return False


# Возвращает выражение без внешних скобок.
def unwrap_parentheses(node):
    while isinstance(node, exp.Paren):
        node = node.this
    return node


# Разбивает условие AND на отдельные предикаты.
def split_conjunctions(node):
    node = unwrap_parentheses(node)
    if isinstance(node, exp.And):
        return split_conjunctions(node.this) + split_conjunctions(node.expression)
    return [node]


# Извлекает целое число из числового литерала, если это возможно.
def nonnegative_integer(node):
    if isinstance(node, exp.Literal) and not node.is_string:
        try:
            value = int(node.this)
            return value if value >= 0 else None
        except ValueError:
            pass
    return None


# Возвращает источники FROM и JOIN текущего SELECT.
def query_sources(select):
    from_ = select.args.get("from_")
    return ([from_.this] if from_ else []) + [j.this for j in select.args.get("joins", [])]


# Разбивает логическое выражение на ветви указанного типа.
def split_alternatives(node, kind=exp.Or):
    node = unwrap_parentheses(node)
    return (
        split_alternatives(node.this, kind) + split_alternatives(node.expression, kind)
        if isinstance(node, kind)
        else [node]
    )


# Извлекает шаблон LIKE и определяет расположение подстановочных символов.
def like_pattern(like):
    value = like.expression
    # Не вычисляем функции SQL и не подставляем неизвестные параметры.
    pattern = value.this if isinstance(value, exp.Literal) and value.is_string else None
    escape = "\\"
    if isinstance(like.parent, exp.Escape) and like.parent.this is like:
        escape_node = like.parent.expression
        if isinstance(escape_node, exp.Literal) and escape_node.is_string:
            escape = escape_node.this
        else:
            escape = None
    valid_escape = escape is not None and len(escape) <= 1
    leading = None
    longest = None
    if pattern is not None and valid_escape:
        leading = pattern.startswith("%") and escape != "%"
        current = longest = 0
        index = 0
        while index < len(pattern):
            char = pattern[index]
            if escape and char == escape:
                index += 1
                if index == len(pattern):
                    # Ошибочный шаблон проверит PostgreSQL.
                    leading = longest = None
                    break
                current += 1
            elif char in "%_":
                longest = max(longest, current)
                current = 0
            else:
                current += 1
            longest = max(longest, current)
            index += 1
    return {
        "operator": "ILIKE" if isinstance(like, exp.ILike) else "LIKE",
        "search_expression": expression_sql(like.this),
        "pattern_expression": expression_sql(value),
        "pattern_value": pattern,
        "escape_character": escape,
        "has_leading_wildcard": leading,
        "longest_literal_run_length": longest,
    }
