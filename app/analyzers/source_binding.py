"""Разрешение источников, уникальности и допустимости NULL."""

from sqlglot import exp

from app.analyzers.expression_matching import canonical_expression
from app.analyzers.sql_structure import query_sources, split_conjunctions, unwrap_parentheses


# Находит метаданные прямого источника с учётом области SELECT и CTE.
def resolve_table(source, scope_id, metadata, cte_names):
    if (
        not isinstance(source, exp.Table)
        or not isinstance(source.this, exp.Identifier)
        or source.catalog
    ):
        return None
    if not source.db and source.name in cte_names:
        return None
    bindings = [
        b
        for b in metadata.get("source_bindings", [])
        if b["scope_id"] == scope_id and b["alias"] == source.alias_or_name
    ]
    if len(bindings) == 1:
        matches = [
            t
            for t in metadata.get("tables", [])
            if (t["schema"], t["name"]) == (bindings[0]["schema"], bindings[0]["name"])
        ]
    else:
        matches = [
            t
            for t in metadata.get("tables", [])
            if t["name"] == source.name
            and (not source.db or t["schema"] == source.db)
            and "sql" in t.get("metadata_origins", ["sql"])
        ]
    return matches[0] if len(matches) == 1 else None


# Проверяет уникальность порядка сортировки по метаданным источника.
def order_uniqueness(select, sid, metadata, cte_names):
    order = select.args.get("order")
    sources = query_sources(select)
    if order is None or len(sources) != 1 or select.args.get("joins"):
        return "unknown"
    table = resolve_table(sources[0], sid, metadata, cte_names)
    if not table:
        return "unknown"
    alias = sources[0].alias_or_name
    output_aliases = {p.alias: p.this for p in select.expressions if isinstance(p, exp.Alias)}
    keys = set()
    for item in order.expressions:
        key = item.this
        if isinstance(key, exp.Column) and not key.table and key.name in output_aliases:
            key = output_aliases[key.name]
        if isinstance(key, exp.Column) and (not key.table or key.table == alias):
            keys.add(key.name)
    constraints = table.get("diagnostics", {}).get("sources", {}).get("constraints", {})
    if constraints.get("status") != "ok":
        return "unknown"
    fields = {f["name"]: f for f in table.get("all_fields", [])}
    for c in constraints.get("data") or []:
        columns = c.get("columns") or []
        nonnull = all(fields.get(n, {}).get("nullable") is False for n in columns)
        if columns and set(columns) <= keys and c.get("is_validated") is True:
            if c.get("kind") == "p" or c.get("kind") == "u" and nonnull:
                return "proven_by_catalog_key"
    return "unknown"


# Связывает выражение с таблицей, её полями и единственным узлом чтения.
def resolve_predicate_source(tree, metadata, nodes, target):
    if not isinstance(tree, exp.Select) or len(list(tree.find_all(exp.Select))) != 1:
        return None, "complex_query_scope"
    if tree.args.get("with_"):
        return None, "cte_or_join_scope"
    from_ = tree.args.get("from_")
    sources = ([from_.this] if from_ else []) + [j.this for j in tree.args.get("joins", [])]
    if not sources or any(
        not isinstance(s, exp.Table) or not isinstance(s.this, exp.Identifier) or s.catalog
        for s in sources
    ):
        return None, "indirect_source"
    bindings = metadata.get("source_bindings", [])
    resolved = {}
    for source in sources:
        alias = source.alias_or_name
        authoritative = [b for b in bindings if b["alias"] == alias and b["scope_id"] == "select_1"]
        if len(authoritative) == 1:
            key = (authoritative[0]["schema"], authoritative[0]["name"])
            candidates = [t for t in metadata.get("tables", []) if (t["schema"], t["name"]) == key]
        else:
            candidates = [
                t
                for t in metadata.get("tables", [])
                if t["name"] == source.name
                and (not source.db or t["schema"] == source.db)
                and "sql" in t.get("metadata_origins", ["sql"])
            ]
        if len(candidates) != 1 or alias in resolved:
            return None, "catalog_relation_ambiguous_or_unavailable"
        table = candidates[0]
        fields = {f["name"]: f["type"] for f in table.get("all_fields", table.get("fields", []))}
        resolved[alias] = (table, fields)
    owners = set()
    for column in target.find_all(exp.Column):
        if column.table:
            candidates = (
                [column.table]
                if column.table in resolved and column.name in resolved[column.table][1]
                else []
            )
        else:
            candidates = [a for a, (_, f) in resolved.items() if column.name in f]
        if len(candidates) != 1:
            return None, "column_source_ambiguous"
        owners.add(candidates[0])
    if len(owners) != 1:
        return None, "expression_spans_sources"
    alias = next(iter(owners))
    table, fields = resolved[alias]
    relation = table.get("diagnostics", {}).get("sources", {}).get("relation", {})
    if relation.get("status") != "ok" or (relation.get("data") or {}).get("relation_kind") not in {
        "r",
        "m",
    }:
        return None, "view_partition_or_unknown_relation"
    scans = [
        n
        for n in nodes
        if n.get("relation") == table["name"]
        and n.get("schema") == table["schema"]
        and n.get("alias") == alias
    ]
    if len(scans) != 1:
        return None, "scan_mapping_ambiguous_or_optimized_away"
    return (table, scans[0], fields, {alias}), None


# Связывает столбец с единственным прямым источником SELECT.
def resolve_direct_column(select, sid, key, metadata, cte_names):
    sources = query_sources(select)
    if len(sources) != 1 or not isinstance(key, exp.Column):
        return None
    source = sources[0]
    table = resolve_table(source, sid, metadata, cte_names)
    if not table or key.table and key.table != source.alias_or_name:
        return None
    fields = {x["name"]: x for x in table.get("all_fields", [])}
    if key.name not in fields:
        return None
    return source, table, fields[key.name]


# Проверяет, исключён ли NULL ограничениями столбца или условиями запроса.
def column_nullability(select, key, resolved, metadata):
    if not resolved:
        return "unknown", "source_not_resolved"
    source, table, field = resolved
    fields = {x["name"]: x["type"] for x in table.get("all_fields", [])}
    where = select.args.get("where")
    if where:
        for predicate in split_conjunctions(where.this):
            predicate = unwrap_parentheses(predicate)
            test = (
                unwrap_parentheses(predicate.this) if isinstance(predicate, exp.Not) else predicate
            )
            if isinstance(test, exp.Is) and (
                isinstance(predicate, exp.Not) != bool(test.args.get("negate"))
            ):
                if isinstance(test.expression, exp.Null):
                    try:
                        if canonical_expression(
                            test.this, fields, {source.alias_or_name}
                        ) == canonical_expression(key, fields, {source.alias_or_name}):
                            return "not_null", "where_is_not_null"
                    except (ValueError, KeyError):
                        pass
    if field.get("nullable") is not False:
        return "nullable_or_unproven", "column_allows_null_or_other_constraints_unchecked"
    constraints = table.get("diagnostics", {}).get("sources", {}).get("constraints", {})
    relevant = [
        c
        for c in constraints.get("data") or []
        if key.name in (c.get("columns") or []) and c.get("kind") in {"n", "p"}
    ]
    if any(c.get("kind") == "n" and c.get("is_validated") is not True for c in relevant):
        return "unknown", "not_null_constraint_not_validated"
    if any(c.get("is_validated") is True and c.get("is_enforced") is not False for c in relevant):
        return "not_null", "validated_catalog_constraint"
    try:
        version = int(metadata.get("version_number", 0))
    except (ValueError, TypeError):
        version = 0
    if 0 < version < 180000:
        return "not_null", "pre18_column_not_null_flag"
    return "unknown", "constraint_validation_not_established"


# Определяет, обращается ли подзапрос к источнику внешнего запроса.
def is_correlated(inner, outer_resolved, inner_resolved):
    if not outer_resolved or not inner_resolved:
        return None
    local = inner_resolved[0].alias_or_name
    external = outer_resolved[0].alias_or_name
    fields = {x["name"] for x in inner_resolved[1].get("all_fields", [])}
    for column in inner.find_all(exp.Column):
        if column.table and column.table != local:
            return True if column.table == external else None
        if not column.table and column.name not in fields:
            return None
    return False


# Проверяет уникальность выбранных столбцов по индексам и ограничениям.
def unique_projection_key(select, sid, metadata, ctes):
    if len(query_sources(select)) != 1 or select.args.get("joins") or select.args.get("group"):
        return None
    source = query_sources(select)[0]
    table = resolve_table(source, sid, metadata, ctes)
    if table is None:
        return None
    values = [p.this if isinstance(p, exp.Alias) else p for p in select.expressions]
    if any(not isinstance(p, (exp.Column, exp.Literal, exp.Null)) for p in values):
        return None
    fields = {f["name"]: f for f in table.get("all_fields", [])}
    chosen = set()
    for projection in select.expressions:
        value = projection.this if isinstance(projection, exp.Alias) else projection
        if (
            isinstance(value, exp.Column)
            and value.name in fields
            and (not value.table or value.table == source.alias_or_name)
        ):
            chosen.add(value.name)
    constraints = table.get("diagnostics", {}).get("sources", {}).get("constraints", {})
    relation = table.get("diagnostics", {}).get("sources", {}).get("relation", {})
    data = relation.get("data") or {}
    if (
        constraints.get("status") != "ok"
        or data.get("relation_kind") != "r"
        or data.get("has_inheritance_children") is not False
    ):
        return None
    for c in constraints.get("data") or []:
        keys = c.get("columns") or []
        if (
            c.get("kind") == "p"
            and c.get("is_validated") is True
            and c.get("is_enforced") is not False
            and keys
            and set(keys) <= chosen
        ):
            if all(
                column_nullability(
                    select,
                    exp.column(k, table=source.alias_or_name),
                    (source, table, fields[k]),
                    metadata,
                )[0]
                == "not_null"
                for k in keys
            ):
                return keys
    return None
