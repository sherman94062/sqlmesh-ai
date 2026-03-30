"""SQLMesh project introspection via the Context API."""

import functools
import re
from pathlib import Path

from sqlmesh.core.context import Context


def _clean_fqn(fqn: str) -> str:
    """Strip quotes and catalog prefix from fully qualified names.

    '"db"."tpch"."stg_orders"' -> 'tpch.stg_orders'
    """
    clean = fqn.replace('"', '')
    # Remove catalog (first segment) if 3-part name
    parts = clean.split(".")
    if len(parts) == 3:
        return f"{parts[1]}.{parts[2]}"
    return clean


@functools.lru_cache(maxsize=1)
def get_context(project_path: str = ".") -> Context:
    """Load and cache the SQLMesh context."""
    return Context(paths=project_path)


def reload_context(project_path: str = ".") -> Context:
    """Force-reload the context (e.g. after model changes)."""
    get_context.cache_clear()
    return get_context(project_path)


def introspect_project(project_path: str = ".") -> dict:
    """Return structured metadata for every model in the project."""
    ctx = get_context(project_path)
    models = []
    for fqn, model in sorted(ctx.models.items()):
        fqn_str = str(fqn)
        # Skip external / built-in models
        if "tpch" not in fqn_str:
            continue

        col_types = model.columns_to_types or {}
        col_descs = model.column_descriptions or {}

        columns = [
            {
                "name": col_name,
                "type": str(col_type),
                "description": col_descs.get(col_name, ""),
            }
            for col_name, col_type in col_types.items()
        ]

        models.append(
            {
                "name": _clean_fqn(str(fqn)),
                "description": model.description or "",
                "kind": str(model.kind.name) if model.kind else "unknown",
                "grain": [str(g) for g in (model.grains or [])],
                "columns": columns,
                "depends_on": [_clean_fqn(str(d)) for d in model.depends_on],
            }
        )

    return {"project": "tpch", "model_count": len(models), "models": models}


def format_context_for_llm(project_path: str = ".") -> str:
    """Format project metadata as a concise string for LLM system prompts."""
    info = introspect_project(project_path)
    lines = [f"SQLMesh project: {info['project']}  ({info['model_count']} models)\n"]

    for m in info["models"]:
        lines.append(f"### {m['name']}  (kind={m['kind']})")
        if m["description"]:
            lines.append(f"  {m['description']}")
        if m["grain"]:
            lines.append(f"  grain: {', '.join(m['grain'])}")
        if m["depends_on"]:
            lines.append(f"  depends_on: {', '.join(m['depends_on'])}")
        if m["columns"]:
            lines.append("  columns:")
            for c in m["columns"]:
                desc = f"  -- {c['description']}" if c["description"] else ""
                lines.append(f"    {c['name']} {c['type']}{desc}")
        lines.append("")

    return "\n".join(lines)
