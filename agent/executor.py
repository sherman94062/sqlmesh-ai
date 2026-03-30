"""Execute SQL queries against the SQLMesh DuckDB warehouse."""

import re
import time

from .introspection import get_context


_FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)


def _validate_select_only(sql: str) -> dict:
    """Ensure the query is read-only."""
    match = _FORBIDDEN.search(sql)
    if match:
        return {"valid": False, "error": f"Forbidden keyword: {match.group()}"}
    return {"valid": True, "error": None}


def execute_query(sql: str, project_path: str = ".") -> dict:
    """Run a SELECT query and return results as a dict."""
    validation = _validate_select_only(sql)
    if not validation["valid"]:
        raise ValueError(f"Query blocked: {validation['error']}")

    ctx = get_context(project_path)
    start = time.time()
    df = ctx.fetchdf(sql)
    elapsed_ms = int((time.time() - start) * 1000)

    return {
        "columns": list(df.columns),
        "rows": df.to_dict("records"),
        "row_count": len(df),
        "elapsed_ms": elapsed_ms,
    }


def format_results(result: dict) -> str:
    """Pretty-print query results for display."""
    if result["row_count"] == 0:
        return "No rows returned."

    cols = result["columns"]
    rows = result["rows"]

    # Calculate column widths
    widths = {c: len(c) for c in cols}
    for row in rows:
        for c in cols:
            widths[c] = max(widths[c], len(str(row.get(c, ""))))

    header = " | ".join(c.ljust(widths[c]) for c in cols)
    sep = "-+-".join("-" * widths[c] for c in cols)
    body = "\n".join(
        " | ".join(str(row.get(c, "")).ljust(widths[c]) for c in cols) for row in rows
    )

    return f"{header}\n{sep}\n{body}\n\n({result['row_count']} rows, {result['elapsed_ms']}ms)"
