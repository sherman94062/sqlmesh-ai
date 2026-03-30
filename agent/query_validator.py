"""Validate AI-generated query results against source data."""

import re

import anthropic

from .introspection import get_context, format_context_for_llm
from .llm_logger import logged_create


def validate_query(sql: str, question: str, project_path: str = ".") -> dict:
    """Run a suite of validation checks on an AI-generated query and its results."""
    ctx = get_context(project_path)
    checks = []

    # --- Check 1: SQL structure validation ---
    tables_referenced = _extract_tables(sql)
    checks.append({
        "name": "Tables referenced",
        "status": "info",
        "detail": ", ".join(tables_referenced) if tables_referenced else "(none detected)",
    })

    # --- Check 2: Row count of result vs source tables ---
    try:
        result_df = ctx.fetchdf(f"SELECT COUNT(*) AS cnt FROM ({sql}) AS q")
        result_count = int(result_df["cnt"].iloc[0])
        checks.append({
            "name": "Result row count",
            "status": "pass",
            "detail": f"{result_count} rows returned",
        })

        if result_count == 0:
            checks.append({
                "name": "Empty result warning",
                "status": "warn",
                "detail": "Query returned zero rows — this may indicate a filter that's too restrictive or a JOIN mismatch",
            })
    except Exception as e:
        checks.append({
            "name": "Result row count",
            "status": "fail",
            "detail": f"Could not execute query: {e}",
        })
        return {"checks": checks, "cross_check": None}

    # --- Check 3: Source table row counts ---
    for table in tables_referenced:
        try:
            df = ctx.fetchdf(f"SELECT COUNT(*) AS cnt FROM {table}")
            count = int(df["cnt"].iloc[0])
            status = "pass" if count > 0 else "warn"
            checks.append({
                "name": f"Source: {table}",
                "status": status,
                "detail": f"{count} rows in source table",
            })
        except Exception:
            checks.append({
                "name": f"Source: {table}",
                "status": "fail",
                "detail": "Table not found or inaccessible",
            })

    # --- Check 4: NULL check on result columns ---
    try:
        result_df = ctx.fetchdf(f"SELECT * FROM ({sql}) AS q LIMIT 1")
        columns = list(result_df.columns)
        null_cols = []
        if result_count > 0:
            null_check_parts = [
                f"SUM(CASE WHEN {col} IS NULL THEN 1 ELSE 0 END) AS null_{i}"
                for i, col in enumerate(columns)
            ]
            null_sql = f"SELECT {', '.join(null_check_parts)} FROM ({sql}) AS q"
            null_df = ctx.fetchdf(null_sql)
            for i, col in enumerate(columns):
                null_count = int(null_df.iloc[0][f"null_{i}"])
                if null_count > 0:
                    null_cols.append(f"{col} ({null_count} nulls)")

        if null_cols:
            checks.append({
                "name": "NULL values detected",
                "status": "warn",
                "detail": ", ".join(null_cols),
            })
        else:
            checks.append({
                "name": "NULL check",
                "status": "pass",
                "detail": "No NULL values in result columns",
            })
    except Exception:
        pass

    # --- Check 5: AI cross-check — generate an alternative query ---
    cross_check = _ai_cross_check(sql, question, project_path)

    return {"checks": checks, "cross_check": cross_check}


def _extract_tables(sql: str) -> list[str]:
    """Extract table references from SQL."""
    pattern = r'\b(tpch\.\w+)\b'
    tables = list(set(re.findall(pattern, sql, re.IGNORECASE)))
    return sorted(tables)


def _ai_cross_check(sql: str, question: str, project_path: str = ".") -> dict:
    """Ask Claude to generate an independent verification query."""
    schema_context = format_context_for_llm(project_path)

    client = anthropic.Anthropic()
    response = logged_create(
        client,
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        system=f"""You are a data validation expert. Given a question and the SQL that was
generated to answer it, write a DIFFERENT verification query that checks the answer
from a different angle.

For example:
- If the original aggregates by segment, verify by summing the parts and checking the total
- If the original uses a JOIN, verify the JOIN didn't drop or duplicate rows
- If the original filters, verify the filter boundaries are correct

Return a JSON object with:
- "verification_sql": the alternative SQL query (PostgreSQL dialect, use tpch.* table names)
- "what_it_checks": one sentence explaining what this query validates
- "how_to_compare": one sentence explaining how to compare the results

Return ONLY the JSON, no markdown fences.

{schema_context}""",
        messages=[{
            "role": "user",
            "content": f"Question: {question}\n\nGenerated SQL:\n{sql}",
        }],
    )

    import json
    try:
        raw = response.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        return json.loads(raw)
    except (json.JSONDecodeError, IndexError):
        return None
