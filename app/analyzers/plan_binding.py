"""Обход плана и сопоставление его условий с SQL."""

from sqlglot.errors import SqlglotError

from app.analyzers.expression_matching import canonical_expression
from app.analyzers.sql_parser import parse_expression
from app.analyzers.sql_structure import COMPARISON_TYPES as COMPARISONS
from app.analyzers.sql_structure import split_conjunctions


# Выбирает основные оценки объёма данных из узла плана.
def plan_metrics(node):
    return {
        k: node.get(k)
        for k in ("path", "node_type", "total_cost", "plan_rows", "plan_width", "estimated_bytes")
    }


# Возвращает непосредственные дочерние узлы плана.
def plan_children(node, nodes):
    return [n for n in nodes if n["parent_path"] == node["path"]]


# Возвращает дочерние операции, исключая отдельные подзапросы плана.
def pipeline_children(node, nodes):
    return [
        n
        for n in nodes
        if n["parent_path"] == node["path"]
        and n.get("parent_relationship") not in {"InitPlan", "SubPlan"}
    ]


# Выбирает основной поток операций без ветвей InitPlan и SubPlan.
def main_pipeline(nodes):
    excluded = [n["path"] for n in nodes if n.get("parent_relationship") in {"InitPlan", "SubPlan"}]
    return [
        n
        for n in nodes
        if not any(n["path"] == p or n["path"].startswith(p + ".Plans[") for p in excluded)
    ]


# Добавляет к находке метрики и условия выбранных узлов плана.
def attach_plan_evidence(f, selected, nodes):
    f["plan_nodes"] = [
        dict(
            **plan_metrics(n),
            strategy=n.get("strategy"),
            input_nodes=[plan_metrics(c) for c in pipeline_children(n, nodes)],
            conditions=n.get("conditions", {}),
        )
        for n in selected
    ]
    f["plan_mapping_status"] = "matched_simple_scope" if selected else "no_explicit_node"


# Находит индексные узлы, относящиеся к выбранному чтению таблицы.
def selected_index_nodes(scan, nodes):
    # Связываем Bitmap Index Scan только с его родительским чтением таблицы.
    return [
        n
        for n in nodes
        if n.get("index_name")
        and (n["path"] == scan["path"] or n["path"].startswith(scan["path"] + ".Plans["))
    ]


# Сопоставляет предикат с условиями чтения и фильтрации в плане.
def match_predicate_to_plan(predicate, scan, nodes, fields, aliases):
    expected = canonical_expression(predicate, fields, aliases)
    evidence = []
    relevant = [scan] + [n for n in selected_index_nodes(scan, nodes) if n is not scan]
    for node in relevant:
        for role in ("Filter", "Index Cond", "Recheck Cond"):
            raw = node.get("conditions", {}).get(role)
            if not raw:
                continue
            try:
                leaves = split_conjunctions(parse_expression(raw))
                matches = [
                    leaf
                    for leaf in leaves
                    if isinstance(leaf, COMPARISONS)
                    and canonical_expression(leaf, fields, aliases) == expected
                ]
            except (SqlglotError, ValueError, KeyError):
                continue
            if matches:
                evidence.append(
                    {
                        "path": node["path"],
                        "node_type": node["node_type"],
                        "role": role,
                        "condition": raw,
                        "index_name": node.get("index_name"),
                    }
                )
    return evidence


# Находит узел подзаплана, соответствующий внутреннему источнику.
def find_subplan(inner_resolved, nodes):
    if not inner_resolved:
        return None
    source, table, _ = inner_resolved
    candidates = []
    for node in nodes:
        if not node.get("subplan_name"):
            continue
        subtree = [
            n
            for n in nodes
            if n["path"] == node["path"] or n["path"].startswith(node["path"] + ".Plans[")
        ]
        if any(
            n.get("schema") == table["schema"]
            and n.get("relation") == table["name"]
            and n.get("alias") == source.alias_or_name
            for n in subtree
        ):
            candidates.append(node)
    return candidates[0] if len(candidates) == 1 else None
