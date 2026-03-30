"""Generate new SQLMesh model files from natural language descriptions."""

from pathlib import Path

import anthropic

from .introspection import format_context_for_llm, reload_context
from .llm_logger import logged_create

SYSTEM_PROMPT = """You are a SQLMesh model generator for a PostgreSQL project.
Generate a complete, valid SQLMesh model file given the user's description and the existing schema.

Format:
MODEL (
  name tpch.<model_name>,
  kind FULL,
  grain <grain_column>,
  description '<description>',
  audits (
    not_null(columns := (<key_columns>))
  )
);

<PostgreSQL SQL SELECT query>

Rules:
- Only reference models that exist in the schema context below
- Use fully qualified names (tpch.<model>) in FROM/JOIN clauses
- Use PostgreSQL SQL dialect
- Include appropriate audits (not_null on key columns, unique_values on grain)
- Return ONLY the model file content, no markdown fences or explanation

{schema_context}"""


def generate_model(description: str, project_path: str = ".") -> dict:
    """Generate a SQLMesh model from a natural language description."""
    schema_context = format_context_for_llm(project_path)
    system = SYSTEM_PROMPT.format(schema_context=schema_context)

    client = anthropic.Anthropic()
    response = logged_create(
        client,
        model="claude-sonnet-4-20250514",
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": description}],
    )

    model_sql = response.content[0].text.strip()

    # Try to extract the model name for the suggested filename
    import re
    name_match = re.search(r"name\s+(tpch\.\w+)", model_sql)
    suggested_name = name_match.group(1).replace("tpch.", "") if name_match else "new_model"

    return {
        "description": description,
        "model_sql": model_sql,
        "suggested_filename": f"models/marts/{suggested_name}.sql",
    }


def save_model(model_sql: str, filepath: str, project_path: str = ".") -> str:
    """Write a generated model to disk and reload the context."""
    path = Path(project_path) / filepath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(model_sql + "\n")
    reload_context(project_path)
    return str(path)
