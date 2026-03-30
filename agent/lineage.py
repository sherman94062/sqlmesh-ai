"""Model and column-level lineage using SQLMesh's built-in lineage engine."""

from collections import defaultdict

import anthropic

from .introspection import get_context, _clean_fqn
from .llm_logger import logged_create


def get_model_lineage(project_path: str = ".") -> dict:
    """Return the full model-level dependency graph."""
    ctx = get_context(project_path)
    graph = {}
    for fqn, model in ctx.models.items():
        fqn_str = str(fqn)
        if "tpch" not in fqn_str:
            continue
        graph[_clean_fqn(fqn_str)] = [_clean_fqn(str(d)) for d in model.depends_on]
    return graph


def _resolve_model_key(model_name: str, project_path: str = ".") -> str:
    """Resolve a short model name like 'tpch.revenue_by_segment' to the full quoted key."""
    ctx = get_context(project_path)
    for fqn in ctx.models:
        if model_name in str(fqn).replace('"', ''):
            return str(fqn)
    raise ValueError(f"Model not found: {model_name}")


def get_column_lineage(
    model_name: str, column_name: str, project_path: str = "."
) -> dict:
    """Trace a column back to its upstream sources using SQLMesh's lineage API."""
    from sqlmesh.core.lineage import lineage

    ctx = get_context(project_path)
    model_key = _resolve_model_key(model_name, project_path)
    model = ctx.models[model_key]

    try:
        node = lineage(column_name, model)
    except Exception as e:
        return {"model": model_name, "column": column_name, "error": str(e)}

    # Walk the tree to collect upstream model -> columns mapping
    upstream = defaultdict(set)
    _walk_lineage_node(node, upstream)

    result = {k: sorted(v) for k, v in upstream.items()}
    return {"model": model_name, "column": column_name, "upstream": result}


def _walk_lineage_node(node, upstream: dict):
    """Recursively walk lineage nodes to collect upstream sources."""
    for child in node.downstream:
        name = str(child.name)
        # Parse source table from the expression
        if child.expression:
            expr_sql = child.expression.sql()
            # Extract table name from expressions like '"db"."tpch"."stg_lineitem" AS "li"'
            table_part = expr_sql.split(" AS ")[0].strip() if " AS " in expr_sql else expr_sql
            clean_table = _clean_fqn(table_part)
            # Extract column name from node name like '"li"."extended_price"'
            col_parts = name.replace('"', '').split(".")
            col_name = col_parts[-1] if col_parts else name
            upstream[clean_table].add(col_name)

        # Recurse into deeper lineage
        if child.downstream:
            _walk_lineage_node(child, upstream)


def _format_lineage_for_prompt(model_name: str, project_path: str = ".") -> str:
    """Build a lineage summary string for LLM consumption."""
    graph = get_model_lineage(project_path)
    lines = ["Model-level lineage for project:\n"]
    for model, deps in sorted(graph.items()):
        arrow = " -> " + ", ".join(deps) if deps else " (no upstream)"
        lines.append(f"  {model}{arrow}")
    return "\n".join(lines)


def explain_lineage(model_name: str, project_path: str = ".") -> str:
    """Use Claude to explain lineage for a model in plain English."""
    lineage_text = _format_lineage_for_prompt(model_name, project_path)

    ctx = get_context(project_path)
    model_key = _resolve_model_key(model_name, project_path)
    model = ctx.models.get(model_key)
    model_desc = model.description if model else "unknown model"

    client = anthropic.Anthropic()
    response = logged_create(
        client,
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        system="You are a data lineage expert. Explain the data lineage clearly and concisely.",
        messages=[
            {
                "role": "user",
                "content": (
                    f"Explain the lineage for model '{model_name}' ({model_desc}).\n\n"
                    f"{lineage_text}"
                ),
            }
        ],
    )
    return response.content[0].text
