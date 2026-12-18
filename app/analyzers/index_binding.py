"""Сведения об индексах и их соответствии выражениям поиска."""

from sqlglot import exp
from sqlglot.errors import SqlglotError

from app.analyzers.expression_matching import canonical_expression
from app.analyzers.sql_parser import parse_expression


# Оценивает применимость индексов к выражению поиска.
def index_candidates(table, search, fields, aliases, evidence, *, trigram_search=False):
    source = table.get("diagnostics", {}).get("sources", {}).get("indexes", {})
    if source.get("status") != "ok":
        return None, []
    expected = canonical_expression(search, fields, aliases)
    candidates = []
    for index in source.get("data") or []:
        for key in index.get("keys", []):
            if key.get("expression"):
                try:
                    actual = canonical_expression(parse_expression(key["expression"]), fields, {""})
                except (SqlglotError, ValueError, KeyError):
                    continue
            elif key.get("column_name"):
                actual = ("column", key["column_name"])
            else:
                continue
            if actual != expected:
                continue
            trigram = (index.get("access_method"), key.get("operator_class")) in {
                ("gin", "gin_trgm_ops"),
                ("gist", "gist_trgm_ops"),
            }
            observed = any(
                e["role"] == "Index Cond" and e["index_name"] == index["name"] for e in evidence
            )
            flags_ok = all(index.get(k) is True for k in ("is_valid", "is_ready", "is_live"))
            reasons = []
            if not flags_ok:
                reasons.append("index_flags_not_ready_or_unknown")
            if index.get("predicate"):
                reasons.append("partial_predicate_implication_not_proven")
            if key.get("position", 1) != 1 and index.get("access_method") == "btree":
                reasons.append("preceding_index_keys_not_checked")
            if trigram_search and not trigram:
                reasons.append("not_a_trigram_search_index")
            status = "observed_predicate_access" if observed else "requires_planner_check"
            if not flags_ok and not observed:
                status = "unusable_or_unknown_flags"
            candidates.append(
                {
                    "index_name": index["name"],
                    "access_method": index.get("access_method"),
                    "key_position": key.get("position"),
                    "key_expression": key.get("expression"),
                    "is_trigram": trigram,
                    "status": status,
                    "unproven_conditions": reasons
                    + (
                        []
                        if observed
                        else ["operator_type_collation_and_cost_require_planner_check"]
                    ),
                }
            )
    return True, candidates


# Находит индексы по столбцам, используемым в выражении поиска.
def base_column_indexes(table, search):
    source = table.get("diagnostics", {}).get("sources", {}).get("indexes", {})
    if source.get("status") != "ok":
        return None, []
    columns = {c.name for c in search.find_all(exp.Column)}
    found = [
        {
            "index_name": i["name"],
            "column_name": k["column_name"],
            "key_position": k.get("position"),
            "applicability": "not_proven",
        }
        for i in source.get("data") or []
        for k in i.get("keys", [])
        if k.get("column_name") in columns
    ]
    return bool(found), found
