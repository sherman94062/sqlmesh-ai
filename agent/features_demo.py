"""Interactive demos of SQLMesh's unique features for the showcase tab."""

from pathlib import Path

from .introspection import get_context, _clean_fqn, introspect_project
from .lineage import get_column_lineage, get_model_lineage


def demo_plan_diff(project_path: str = ".") -> dict:
    """Show what sqlmesh plan produces — diffs, changed models, unchanged models."""
    ctx = get_context(project_path)

    import logging
    logging.getLogger("sqlmesh").setLevel(logging.ERROR)
    try:
        plan = ctx.plan(environment="prod", no_prompts=True, skip_backfill=True)
    except Exception as e:
        return {"has_changes": False, "note": str(e)}
    finally:
        logging.getLogger("sqlmesh").setLevel(logging.WARNING)

    if not plan.context_diff.has_changes:
        # Show what a clean plan looks like
        info = introspect_project(project_path)
        return {
            "has_changes": False,
            "model_count": info["model_count"],
            "note": (
                "No changes detected. All models match the deployed state. "
                "SQLMesh skips execution entirely — dbt would still run every model."
            ),
        }

    added = [_clean_fqn(str(s)) for s in plan.context_diff.added]
    removed = [_clean_fqn(str(s)) for s in plan.context_diff.removed_snapshots.keys()]

    diffs = {}
    for name in plan.context_diff.modified_snapshots:
        try:
            text = plan.context_diff.text_diff(name)
            if text:
                diffs[_clean_fqn(str(name))] = text
        except Exception:
            diffs[_clean_fqn(str(name))] = "(diff unavailable)"

    return {
        "has_changes": True,
        "added": added,
        "removed": removed,
        "modified": diffs,
    }


def demo_column_lineage(project_path: str = ".") -> dict:
    """Trace total_revenue in customer_lifetime_value through the full DAG."""
    model = "tpch.customer_lifetime_value"
    column = "total_revenue"

    result = get_column_lineage(model, column, project_path)

    # Also trace a second column for comparison
    result2 = get_column_lineage(model, "region_name", project_path)

    return {
        "primary": result,
        "secondary": result2,
        "model_graph": get_model_lineage(project_path),
    }


def demo_virtual_environments(project_path: str = ".") -> dict:
    """Show how SQLMesh environments work — zero-copy promotion via view swaps."""
    ctx = get_context(project_path)

    # List current environments
    try:
        environments = ctx.state_reader.get_environments()
        env_names = [env.name for env in environments]
    except Exception:
        env_names = ["(could not read environments)"]

    # Show what the physical layer looks like
    # Get a sample snapshot to show the hash-based physical table
    physical_tables = []
    for fqn, model in list(ctx.models.items())[:5]:
        fqn_str = str(fqn)
        if "tpch" not in fqn_str:
            continue
        for snap_id, snap in ctx.snapshots.items():
            if str(snap_id) == fqn_str:
                physical_tables.append({
                    "model": _clean_fqn(fqn_str),
                    "physical_table": snap.table_name(),
                    "kind": str(model.kind.name) if model.kind else "?",
                })
                break

    return {
        "environments": env_names,
        "physical_tables": physical_tables,
    }


def demo_incremental(project_path: str = ".") -> dict:
    """Show the incremental-by-time-range model and how @start_date/@end_date work."""
    # Read the model source
    model_path = Path(project_path) / "models" / "marts" / "daily_revenue.sql"
    source_sql = model_path.read_text() if model_path.exists() else "(file not found)"

    # Query actual data to show it works
    ctx = get_context(project_path)
    try:
        df = ctx.fetchdf("""
            SELECT order_date, order_count, total_revenue
            FROM tpch.daily_revenue
            ORDER BY order_date
            LIMIT 10
        """)
        sample_data = df.to_dict("records")
    except Exception as e:
        sample_data = [{"error": str(e)}]

    return {
        "source_sql": source_sql,
        "sample_data": sample_data,
    }


def demo_python_model(project_path: str = ".") -> dict:
    """Show the Python model source, metadata, and results."""
    # Read source code
    model_path = Path(project_path) / "models" / "marts" / "segment_stats.py"
    source_code = model_path.read_text() if model_path.exists() else "(file not found)"

    ctx = get_context(project_path)

    # Get model metadata
    model_key = None
    for fqn in ctx.models:
        if "segment_stats" in str(fqn):
            model_key = str(fqn)
            break

    metadata = {}
    if model_key:
        model = ctx.models[model_key]
        col_types = model.columns_to_types or {}
        metadata = {
            "name": _clean_fqn(model_key),
            "kind": str(model.kind.name) if model.kind else "?",
            "columns": {str(k): str(v) for k, v in col_types.items()},
        }

    # Query results
    try:
        df = ctx.fetchdf("SELECT * FROM tpch.segment_stats ORDER BY revenue_rank")
        results = df.to_dict("records")
    except Exception as e:
        results = [{"error": str(e)}]

    return {
        "source_code": source_code,
        "metadata": metadata,
        "results": results,
    }


def demo_change_categories() -> dict:
    """Explain SQLMesh's automatic change categorization system."""
    return {
        "categories": [
            {
                "name": "BREAKING",
                "description": "Changes the output data. Downstream models must be recomputed.",
                "example": "Adding a WHERE clause that filters rows, changing a JOIN type",
                "dbt_equivalent": "dbt has no equivalent — it always does a full refresh or relies on you to know",
            },
            {
                "name": "NON_BREAKING",
                "description": "Does not change output data. Safe to deploy without recomputing downstream.",
                "example": "Adding a new column, changing a comment, reformatting SQL",
                "dbt_equivalent": "dbt would rebuild all downstream models anyway",
            },
            {
                "name": "INDIRECT_BREAKING",
                "description": "Model itself didn't change, but an upstream BREAKING change propagates through it.",
                "example": "stg_orders changes → revenue_by_segment is indirectly affected",
                "dbt_equivalent": "dbt has no visibility into this — you discover it in production",
            },
            {
                "name": "INDIRECT_NON_BREAKING",
                "description": "Upstream had a NON_BREAKING change. This model is unaffected.",
                "example": "Upstream added a column this model doesn't use",
                "dbt_equivalent": "dbt would still rebuild this model unnecessarily",
            },
            {
                "name": "FORWARD_ONLY",
                "description": "Apply change going forward without backfilling historical data.",
                "example": "Adding a new metric column — old data doesn't need reprocessing",
                "dbt_equivalent": "dbt incremental models with is_incremental() — but manual and error-prone",
            },
            {
                "name": "METADATA",
                "description": "Only metadata changed (description, tags). Zero recomputation needed.",
                "example": "Updating a model description or column description",
                "dbt_equivalent": "dbt would still trigger a full run if the file changed",
            },
        ]
    }
