"""Generate interesting, non-obvious questions by analyzing the actual data."""

import anthropic

from .introspection import format_context_for_llm, get_context
from .llm_logger import logged_create


def suggest_questions(project_path: str = ".") -> list[str]:
    """Analyze actual data and suggest interesting questions a human might not think of."""
    ctx = get_context(project_path)

    # Pull sample data from each mart so Claude can see real values and distributions
    data_samples = {}
    sample_queries = {
        "revenue_by_segment": "SELECT * FROM tpch.revenue_by_segment ORDER BY total_revenue DESC",
        "orders_by_region": "SELECT * FROM tpch.orders_by_region ORDER BY total_revenue DESC",
        "customer_lifetime_value": """
            SELECT customer_name, market_segment, nation_name, region_name,
                   total_revenue, order_count, first_order_date, last_order_date
            FROM tpch.customer_lifetime_value
            ORDER BY total_revenue DESC
            LIMIT 10
        """,
        "daily_revenue": """
            SELECT order_date, order_count, total_revenue
            FROM tpch.daily_revenue
            ORDER BY total_revenue DESC
            LIMIT 10
        """,
        "segment_stats": "SELECT * FROM tpch.segment_stats ORDER BY revenue_rank",
    }

    for name, sql in sample_queries.items():
        try:
            df = ctx.fetchdf(sql)
            data_samples[name] = df.to_string(index=False, max_rows=10)
        except Exception:
            pass

    schema_context = format_context_for_llm(project_path)

    data_context = "\n\n".join(
        f"### {name}\n```\n{sample}\n```"
        for name, sample in data_samples.items()
    )

    client = anthropic.Anthropic()
    response = logged_create(
        client,
        model="claude-sonnet-4-20250514",
        max_tokens=1024,
        system="""You are a data analyst looking at a TPC-H dataset in SQLMesh.
Given the schema and actual data samples below, suggest 8 interesting questions
that would reveal non-obvious insights. Go beyond simple aggregations.

Think about:
- Anomalies or outliers in the data
- Correlations between dimensions (segment + region, order timing)
- Concentration risk (is revenue too dependent on a few customers?)
- Comparative analysis (which segments/regions punch above their weight?)
- Time-based patterns (seasonality, trends, gaps)
- Pareto analysis (do 20% of customers drive 80% of revenue?)

Return ONLY a JSON array of 8 question strings. No explanation, no markdown.
Example: ["Question 1?", "Question 2?", ...]""",
        messages=[{
            "role": "user",
            "content": f"Schema:\n{schema_context}\n\nActual data:\n{data_context}",
        }],
    )

    import json
    try:
        raw = response.content[0].text.strip()
        # Handle possible markdown fences
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        questions = json.loads(raw)
        if not isinstance(questions, list):
            return []
        # Escape dollar signs so Streamlit doesn't render them as LaTeX
        return [q.replace("$", "\\$") for q in questions]
    except (json.JSONDecodeError, IndexError):
        return []
