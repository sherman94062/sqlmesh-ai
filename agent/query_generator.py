"""Generate SQL from natural language using Claude + SQLMesh metadata."""

import re

import anthropic

from .introspection import format_context_for_llm
from .llm_logger import logged_create

SYSTEM_PROMPT = """You are a SQL expert working with a SQLMesh project on PostgreSQL.
Given the schema context below, translate the user's natural language question into a single SELECT query.

Rules:
- Use PostgreSQL SQL dialect
- Use fully qualified table names (e.g. tpch.revenue_by_segment)
- Only SELECT queries — never modify data
- Prefer mart/aggregate models when they answer the question directly
- Return ONLY the SQL query, no explanation or markdown fences

{schema_context}"""


def generate_query(question: str, project_path: str = ".") -> dict:
    """Convert a natural language question to SQL."""
    schema_context = format_context_for_llm(project_path)
    system = SYSTEM_PROMPT.format(schema_context=schema_context)

    client = anthropic.Anthropic()
    response = logged_create(
        client,
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        system=system,
        messages=[{"role": "user", "content": question}],
    )

    raw = response.content[0].text.strip()
    # Strip markdown fences if the model included them anyway
    sql = re.sub(r"^```(?:sql)?\n?", "", raw)
    sql = re.sub(r"\n?```$", "", sql).strip()

    return {"question": question, "sql": sql}
