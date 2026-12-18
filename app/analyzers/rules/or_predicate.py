"""Реализация правила or_predicate."""

from sqlglot import exp

from app.analyzers.context import AnalysisContext
from app.analyzers.expression_matching import canonical_expression, matches_predicate
from app.analyzers.findings import Finding, predicate_finding
from app.analyzers.index_binding import index_candidates
from app.analyzers.source_binding import resolve_predicate_source
from app.analyzers.sql_structure import expression_clause, split_alternatives, split_conjunctions


# AP04: проверяет всю группу OR, её ветви и фактический способ доступа в плане.
def check_or(select, node, sid, tree, metadata, plan):
    f = predicate_finding("AP04", node, sid)
    f.update(
        or_branch_count=len(split_alternatives(node)),
        predicate_plan_roles=[],
        branches=[],
        bitmap_or_present=False,
        bitmap_or_group_mapping="not_established",
        branches_disjoint="not_assessed",
        in_expression_candidate=None,
    )
    if select is not tree or expression_clause(node) != "where":
        f["evidence"].append("Эта область OR требует отдельного сопоставления.")
        return f
    context, reason = resolve_predicate_source(tree, metadata, plan["nodes"], node)
    if not context:
        f["evidence"].append("Нет однозначного источника/узла для всей группы OR: " + reason)
        return f
    table, scan, fields, aliases = context
    f["node_metrics"] = {
        k: scan.get(k) for k in ("path", "node_type", "total_cost", "plan_rows", "plan_width")
    }
    if not any(
        matches_predicate(x.sql(dialect="postgres"), node, fields, aliases)
        for x in split_conjunctions(select.args["where"].this)
    ):
        f["evidence"].append(
            "Группа не является отдельным положительным условием AND; контекст не переписывается."
        )
        return f
    nodes = [
        n
        for n in plan["nodes"]
        if n["path"] == scan["path"] or n["path"].startswith(scan["path"] + ".Plans[")
    ]
    roles = []
    for n in nodes:
        for role, raw in n.get("conditions", {}).items():
            if role in {"Filter", "Index Cond", "Recheck Cond"} and matches_predicate(
                raw, node, fields, aliases
            ):
                roles.append(dict(path=n["path"], role=role, condition=raw))
    f["predicate_plan_roles"] = roles
    branches = split_alternatives(node)
    all_branch_evidence = []
    for branch in branches:
        observed = [
            dict(path=n["path"], index_name=n["index_name"], role="Index Cond")
            for n in nodes
            if n.get("index_name")
            and n.get("conditions", {}).get("Index Cond")
            and matches_predicate(n["conditions"]["Index Cond"], branch, fields, aliases)
        ]
        candidates = []
        catalog = None
        if isinstance(branch, (exp.EQ, exp.GT, exp.GTE, exp.LT, exp.LTE, exp.Like, exp.ILike)):
            try:
                catalog, candidates = index_candidates(
                    table, branch.this, fields, aliases, observed, trigram_search="AP04" == "AP03"
                )
            except (ValueError, KeyError):
                pass
        f["branches"].append(
            dict(
                expression=branch.sql(dialect="postgres"),
                referenced_columns=sorted(
                    {c.sql(dialect="postgres") for c in branch.find_all(exp.Column)}
                ),
                access_status=(
                    "observed_index_condition"
                    if observed
                    else "catalog_candidate_only" if candidates else "not_established"
                ),
                index_candidates=candidates,
                index_evidence=observed,
                index_metadata_status="ok" if catalog else "unknown",
            )
        )
        all_branch_evidence.append(observed)
    bitmap_nodes = [n for n in nodes if n["node_type"] == "BitmapOr"]
    f["bitmap_or_present"] = bool(bitmap_nodes)
    for bitmap in bitmap_nodes:
        children = [n for n in nodes if n["parent_path"] == bitmap["path"]]
        possible = []
        for evidence in all_branch_evidence:
            possible.append(
                {
                    i
                    for i, c in enumerate(children)
                    if any(
                        e["path"] == c["path"] or e["path"].startswith(c["path"] + ".Plans[")
                        for e in evidence
                    )
                }
            )

        # Проверяет возможность назначить каждой ветви отдельный индексный узел.
        def assign(i, used):
            return (
                True
                if i == len(possible)
                else any(assign(i + 1, used | {j}) for j in possible[i] - used)
            )

        if len(children) == len(branches) and roles and assign(0, set()):
            f["bitmap_or_group_mapping"] = "matched"
            break
    if not bitmap_nodes:
        f["bitmap_or_group_mapping"] = "not_present"
    f["status"] = (
        "bitmap_or_group_observed"
        if f["bitmap_or_group_mapping"] == "matched"
        else ("or_group_filter_observed" if roles else "or_group_plan_mapping_unknown")
    )
    if f["status"] == "bitmap_or_group_observed":
        f["evidence"].append(
            "Группа и отдельные индексные ветви сопоставлены с BitmapOr. OR не объявляется ошибкой."
        )
    else:
        f["recommendations"].append(
            "Проверьте селективность и фактическую работу ветвей; число OR и наличие ключа индекса не доказывают замедление."
        )
    simple = all(
        isinstance(b, exp.EQ)
        and isinstance(b.this, exp.Column)
        and isinstance(b.expression, exp.Literal)
        for b in branches
    )
    if simple:
        keys = [canonical_expression(b.this, fields, aliases) for b in branches]
        if all(k == keys[0] for k in keys) and len({b.expression.is_string for b in branches}) == 1:
            replacement = exp.In(
                this=branches[0].this.copy(), expressions=[b.expression.copy() for b in branches]
            )
            f["in_expression_candidate"] = replacement.sql(dialect="postgres")
            # Показываем выражение: полный запрос требует проверки областей видимости и повторов.
            f["recommendations"].append(
                "Равенства одного столбца можно рассмотреть в форме IN; это упрощение записи, а не доказанное ускорение."
            )
    f["evidence"].append(
        "UNION/UNION ALL не предлагаются: кратность и пересечения ветвей не доказаны."
    )
    return f


# Проверяет верхние группы OR в WHERE и ON с сохранением порядка обхода SQL.
def analyze(context: AnalysisContext) -> list[Finding]:
    findings = []
    for node in context.tree.walk():
        if not isinstance(node, exp.Or) or expression_clause(node) not in {"where", "on"}:
            continue
        parent = node.parent
        while isinstance(parent, exp.Paren):
            parent = parent.parent
        if isinstance(parent, exp.Or):
            continue
        select = node.find_ancestor(exp.Select)
        if select is not None:
            data = check_or(
                select,
                node,
                context.select_ids[id(select)],
                context.tree,
                context.metadata,
                context.plan,
            )
            findings.append(Finding(data, (context.walk_order[id(node)],)))
    return findings


# Выбирает группы OR в фильтрах и условиях соединения.
def candidates(syntax):
    return [
        item for item in syntax["features"]["or_groups"] if item.get("clause") in {"where", "on"}
    ], False
