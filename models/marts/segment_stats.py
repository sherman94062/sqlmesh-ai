"""Python model demonstrating first-class Python support in SQLMesh.

Unlike dbt (which requires Spark or Snowpark for Python models), SQLMesh
Python models work on any database including PostgreSQL.
"""

import typing as t
from datetime import datetime

import pandas as pd
from sqlmesh import ExecutionContext, model


@model(
    "tpch.segment_stats",
    kind="FULL",
    columns={
        "market_segment": "TEXT",
        "total_revenue": "DOUBLE",
        "order_count": "INT",
        "avg_order_value": "DOUBLE",
        "revenue_rank": "INT",
        "pct_of_total": "DOUBLE",
        "computed_at": "TIMESTAMP",
    },
    description="Market segment statistics computed via Python model - demonstrates Python model support",
)
def execute(
    context: ExecutionContext,
    start: datetime,
    end: datetime,
    execution_time: datetime,
    **kwargs: t.Any,
) -> pd.DataFrame:
    # Fetch base data using SQL via the virtual layer views
    df = context.fetchdf("""
        SELECT
            c.market_segment,
            SUM(li.extended_price * (1 - li.discount)) AS total_revenue,
            COUNT(DISTINCT o.order_id) AS order_count
        FROM tpch.stg_lineitem AS li
        JOIN tpch.stg_orders AS o ON li.order_id = o.order_id
        JOIN tpch.stg_customers AS c ON o.customer_id = c.customer_id
        GROUP BY c.market_segment
    """)

    # Python-native transformations (this is the value-add over pure SQL)
    df["avg_order_value"] = df["total_revenue"] / df["order_count"]
    df["revenue_rank"] = df["total_revenue"].rank(ascending=False).astype(int)
    df["pct_of_total"] = (df["total_revenue"] / df["total_revenue"].sum() * 100).round(2)
    df["computed_at"] = execution_time

    return df
