"""Streamlit UI for the SQLMesh AI Assistant."""

from dotenv import load_dotenv

load_dotenv()

import streamlit as st

from agent.introspection import get_context, introspect_project, format_context_for_llm
from agent.query_generator import generate_query
from agent.executor import execute_query, format_results
from agent.lineage import get_model_lineage, get_column_lineage, explain_lineage
from agent.plan_explainer import explain_plan
from agent.model_generator import generate_model, save_model
from agent.llm_logger import set_debug, is_debug
from agent.features_demo import (
    demo_plan_diff, demo_column_lineage, demo_virtual_environments,
    demo_incremental, demo_python_model, demo_change_categories,
)

st.set_page_config(page_title="SQLMesh AI Assistant", layout="wide")
st.title("SQLMesh AI Assistant")

# --- Sidebar: Project Overview ---
with st.sidebar:
    st.header("Project Overview")
    try:
        info = introspect_project()
        st.metric("Models", info["model_count"])
        total_cols = sum(len(m["columns"]) for m in info["models"])
        st.metric("Total Columns", total_cols)
        st.caption("PostgreSQL (localhost)")

        with st.expander("Models", expanded=False):
            for m in info["models"]:
                kind = m["kind"]
                st.markdown(f"**{m['name']}** `{kind}`")
                if m["description"]:
                    st.caption(m["description"])
    except Exception as e:
        st.error(f"Could not load project: {e}")
        st.stop()

    st.divider()
    debug_on = st.toggle("LLM Debug Logging", value=is_debug())
    set_debug(debug_on)
    if debug_on:
        st.caption("LLM calls will be logged to the terminal")

# --- Tabs ---
tab_arch, tab_features, tab_ask, tab_plan, tab_lineage, tab_generate = st.tabs(
    ["Architecture", "SQLMesh Features", "Ask a Question", "Plan Explorer", "Lineage Explorer", "Model Generator"]
)

# --- Tab 0: Architecture ---
with tab_arch:
    st.subheader("System Architecture")

    st.markdown("""
This application combines **SQLMesh** (a SQL transformation framework) with **Claude AI**
to create an intelligent data assistant. Here's how the pieces fit together.
""")

    # --- Data Pipeline ---
    st.markdown("### Data Pipeline")
    st.markdown("""
Raw CSV files flow through three transformation layers managed by SQLMesh,
then get materialized into PostgreSQL.
""")

    st.code("""
    CSV Seeds                  Staging (VIEWs)              Marts (TABLEs)
    ─────────                  ───────────────              ──────────────
    region.csv      ──►  seed_region     ──►  stg_region  ─┐
    nation.csv      ──►  seed_nation     ──►  stg_nations ─┤ (joins region)
                                                            │
    customer.csv    ──►  seed_customers  ──►  stg_customers┤
                                                            ├──► revenue_by_segment
    orders.csv      ──►  seed_orders     ──►  stg_orders  ─┤
                                                            ├──► orders_by_region
    lineitem.csv    ──►  seed_lineitem   ──►  stg_lineitem─┤
                                                            └──► customer_lifetime_value
    """, language=None)

    st.markdown("""
| Layer | SQLMesh Kind | What it does | Storage |
|---|---|---|---|
| **Seeds** | `SEED` | Loads CSV files into the database | Tables (source data) |
| **Staging** | `VIEW` | Cleans types, renames columns, joins references | Views (zero storage cost) |
| **Marts** | `FULL` | Business aggregations, the tables users query | Tables (fully refreshed each run) |
""")

    st.markdown("""
**Key SQLMesh behavior:** When you run `sqlmesh plan`, it compares your current model
definitions against what's deployed. Only changed models (and their downstream dependents)
are recomputed. Unchanged models are skipped entirely — no wasted compute.
""")

    # --- AI Architecture ---
    st.markdown("### AI Architecture")
    st.markdown("""
The AI agent sits on top of SQLMesh's Python API. It never accesses the database
directly for metadata — everything flows through the `Context` object.
""")

    st.code("""
    ┌──────────────────────────────────────────────────────────────┐
    │  YOU  ──►  Streamlit UI / CLI                                │
    │              │                                               │
    │              ├── "Ask a Question"                             │
    │              │     │                                          │
    │              │     ▼                                          │
    │              │   query_generator ──► Claude (NL → SQL)        │
    │              │     │          ▲                               │
    │              │     │          │ schema context                │
    │              │     │     introspection ◄── SQLMesh Context    │
    │              │     ▼                                          │
    │              │   executor ──► PostgreSQL ──► results          │
    │              │                                                │
    │              ├── "Plan Explorer"                              │
    │              │     │                                          │
    │              │     ▼                                          │
    │              │   plan_explainer ──► sqlmesh plan (diffs)      │
    │              │     │                     │                    │
    │              │     └──► Claude ◄─────────┘                   │
    │              │           "explain this diff in plain English" │
    │              │                                                │
    │              ├── "Lineage Explorer"                           │
    │              │     │                                          │
    │              │     ├──► column lineage (SQLMesh built-in)     │
    │              │     │     no LLM needed — traces SQL directly  │
    │              │     │                                          │
    │              │     └──► model lineage explanation ──► Claude  │
    │              │                                                │
    │              └── "Model Generator"                            │
    │                    │                                          │
    │                    ▼                                          │
    │                  Claude ──► generates .sql model file         │
    │                    ▲                                          │
    │                    │ existing schema as context               │
    │                    introspection ◄── SQLMesh Context          │
    └──────────────────────────────────────────────────────────────┘
    """, language=None)

    st.markdown("### What each component does")

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("""
**SQLMesh Side**
- **`config.yaml`** — Defines the database connection (PostgreSQL) and model defaults
- **`Context` API** — Python object that loads all models, columns, types, dependencies, and lineage in one call
- **`plan`** — Compares current models vs. deployed state, produces diffs
- **`fetchdf(sql)`** — Executes SQL and returns a pandas DataFrame
- **Column lineage engine** — Parses SQL to trace each column back to its source (no LLM needed)
- **Audits** — Data quality checks (`not_null`, `unique_values`, custom SQL) that run automatically on every plan apply
""")

    with col2:
        st.markdown("""
**AI Agent Side**
- **`introspection.py`** — Reads SQLMesh Context, formats schema for LLM prompts
- **`query_generator.py`** — Sends schema + question to Claude, gets back SQL
- **`executor.py`** — Validates SQL is SELECT-only, runs it, formats results
- **`lineage.py`** — Column tracing (no LLM) + model lineage explanation (LLM)
- **`plan_explainer.py`** — Runs `sqlmesh plan`, sends diffs to Claude for plain-English explanation
- **`model_generator.py`** — Sends schema + description to Claude, gets back a complete `.sql` model file
- **`llm_logger.py`** — Transparent logging of all LLM calls (toggle with sidebar switch)
""")

    st.markdown("### Data Quality")
    st.markdown("""
Every `sqlmesh plan --auto-apply` runs audits automatically. If an audit fails,
the plan is rolled back — bad data never reaches the mart tables.

| Audit | Type | Applied to |
|---|---|---|
| `not_null` | Built-in | Key columns on all mart models |
| `unique_values` | Built-in | Grain columns (ensures no duplicates) |
| `assert_positive_revenue` | Custom SQL | Any model with `total_revenue` |
| `assert_valid_dates` | Custom SQL | Any model with `order_date` |
""")


# --- Tab: SQLMesh Features ---
with tab_features:
    st.subheader("SQLMesh Features Showcase")
    st.markdown("Interactive demos of the features that differentiate SQLMesh from dbt. "
                "Each section is something you can walk through in a technical interview.")

    # --- Feature 1: Plan/Apply ---
    with st.expander("1. Plan/Apply with Diffs", expanded=False):
        st.info("**dbt** just runs transformations blindly. **SQLMesh** shows you exactly "
                "what will change before applying — like `terraform plan` for data.")

        st.markdown("""
**How it works:**
- `sqlmesh plan` compares your current model SQL against what's deployed
- It shows a diff for every changed model
- It identifies which downstream models are affected
- Nothing executes until you approve

**Why this matters:** In production, you want to know the blast radius of a change
*before* it runs. SQLMesh gives you that. dbt does not.
""")

        if st.button("Run Plan Diff Demo", key="demo_plan"):
            with st.spinner("Running sqlmesh plan..."):
                result = demo_plan_diff()
            if not result["has_changes"]:
                st.success(result.get("note", "No changes."))
                if "model_count" in result:
                    st.metric("Models checked", result["model_count"])
            else:
                if result.get("added"):
                    st.success(f"New models: {', '.join(result['added'])}")
                if result.get("removed"):
                    st.warning(f"Removed: {', '.join(result['removed'])}")
                for name, diff in result.get("modified", {}).items():
                    st.markdown(f"**{name}**")
                    st.code(diff, language="diff")

    # --- Feature 2: Column-Level Lineage ---
    with st.expander("2. Column-Level Lineage (Free, Built-In)", expanded=False):
        st.info("**dbt** requires paid Cloud ($$) for column-level lineage. "
                "**SQLMesh** parses your SQL and traces every column for free.")

        st.markdown("""
**How it works:**
- SQLMesh parses the SQL AST of every model
- For any column in any model, it can trace back to the exact source columns
- No external service, no API calls, no cost — just SQL parsing

**Why this matters:** When debugging data issues, you need to know "where does this
number come from?" Column lineage answers that instantly.
""")

        if st.button("Trace Columns in customer_lifetime_value", key="demo_lineage"):
            with st.spinner("Tracing lineage..."):
                result = demo_column_lineage()

            col1, col2 = st.columns(2)
            with col1:
                st.markdown("**`total_revenue`** comes from:")
                primary = result["primary"]
                if primary.get("upstream"):
                    for model, cols in primary["upstream"].items():
                        st.markdown(f"- `{model}`: {', '.join(cols)}")
                else:
                    st.caption("(source column)")

            with col2:
                st.markdown("**`region_name`** comes from:")
                secondary = result["secondary"]
                if secondary.get("upstream"):
                    for model, cols in secondary["upstream"].items():
                        st.markdown(f"- `{model}`: {', '.join(cols)}")
                else:
                    st.caption("(source column)")

            st.caption("Computed by SQL parsing alone — zero LLM calls, zero cost.")

            with st.expander("Full model dependency graph"):
                graph = result["model_graph"]
                for m, deps in sorted(graph.items()):
                    if deps:
                        st.text(f"{m} <- {', '.join(deps)}")
                    else:
                        st.text(f"{m} (source)")

    # --- Feature 3: Virtual Environments ---
    with st.expander("3. Virtual Environments (Zero-Copy)", expanded=False):
        st.info("**dbt** uses git branches + full rebuilds per environment. "
                "**SQLMesh** environments are virtual — promoting dev to prod is just a pointer swap.")

        st.markdown("""
**How it works:**
- SQLMesh stores model outputs in **physical snapshot tables** with hash suffixes
- Each environment (dev, staging, prod) is a set of **views** pointing to snapshots
- Promoting from dev → prod just updates which snapshots the prod views point to
- **No data is copied or recomputed**

**Why this matters:** Environment promotion in dbt means re-running every model in the
target environment. In SQLMesh, it's instant — just view pointer swaps. This saves
compute cost and eliminates the risk of environment drift.
""")

        if st.button("Show Environments & Physical Layer", key="demo_envs"):
            with st.spinner("Reading environments..."):
                result = demo_virtual_environments()

            st.markdown("**Active environments:**")
            for env in result["environments"]:
                st.markdown(f"- `{env}`")

            if result["physical_tables"]:
                st.markdown("**Physical snapshot tables** (hash-based, shared across environments):")
                import pandas as pd
                df = pd.DataFrame(result["physical_tables"])
                st.dataframe(df, use_container_width=True, hide_index=True)

            st.markdown("""
```
Environment "prod"                    Physical Layer
┌──────────────────────┐              ┌─────────────────────────────────────────┐
│ tpch.revenue_by_     │──── view ───►│ sqlmesh__tpch.tpch__revenue_by_        │
│   segment            │              │   segment__3189498112                   │
└──────────────────────┘              └─────────────────────────────────────────┘

Environment "dev"                          same physical table!
┌──────────────────────┐              ┌─────────────────────────────────────────┐
│ tpch.revenue_by_     │──── view ───►│ sqlmesh__tpch.tpch__revenue_by_        │
│   segment            │              │   segment__3189498112                   │
└──────────────────────┘              └─────────────────────────────────────────┘

Promotion = update the view pointer. Zero data copied.
```
""")

    # --- Feature 4: Incremental by Time Range ---
    with st.expander("4. Smart Incremental by Time Range", expanded=False):
        st.info("**dbt** incremental models use `is_incremental()` + manual lookback logic. "
                "**SQLMesh** manages time ranges automatically with `@start_date` / `@end_date`.")

        st.markdown("""
**How it works:**
- You declare `kind INCREMENTAL_BY_TIME_RANGE(time_column = order_date)`
- Use `@start_date` and `@end_date` in your WHERE clause
- SQLMesh tracks which time ranges have been processed
- On each run, it only fills in the missing ranges

**Why this matters:** dbt's `is_incremental()` pattern is error-prone — you have to
manually manage lookback windows, handle late-arriving data, and deal with edge cases.
SQLMesh handles all of this automatically.
""")

        if st.button("Show Incremental Model", key="demo_incr"):
            with st.spinner("Loading..."):
                result = demo_incremental()

            st.markdown("**Model definition** — notice `@start_date` and `@end_date`:")
            st.code(result["source_sql"], language="sql")

            st.markdown("**vs. the dbt equivalent:**")
            st.code("""-- dbt incremental model (manual, error-prone)
{{ config(materialized='incremental', unique_key='order_date') }}

SELECT
    o.order_date,
    COUNT(DISTINCT o.order_id) AS order_count,
    SUM(o.total_price) AS total_revenue
FROM {{ ref('stg_orders') }} AS o

{% if is_incremental() %}
  -- YOU have to figure out the right lookback window
  WHERE o.order_date > (SELECT MAX(order_date) FROM {{ this }})
{% endif %}

GROUP BY o.order_date""", language="sql")

            if result["sample_data"] and "error" not in result["sample_data"][0]:
                st.markdown("**Sample output:**")
                import pandas as pd
                st.dataframe(pd.DataFrame(result["sample_data"]), use_container_width=True, hide_index=True)

    # --- Feature 5: Python Models ---
    with st.expander("5. First-Class Python Models", expanded=False):
        st.info("**dbt** Python models require Spark or Snowpark (limited DB support). "
                "**SQLMesh** Python models work on any database, including PostgreSQL.")

        st.markdown("""
**How it works:**
- Decorate a Python function with `@model()`
- Fetch data with `context.fetchdf()`, transform with pandas, return a DataFrame
- SQLMesh handles writing the result to the database
- Works on Postgres, DuckDB, Snowflake, BigQuery — any supported engine

**Why this matters:** Sometimes SQL isn't the right tool — ML feature engineering,
statistical calculations, API calls, or complex business logic are easier in Python.
SQLMesh makes this a first-class citizen on any database.
""")

        if st.button("Show Python Model", key="demo_python"):
            with st.spinner("Loading..."):
                result = demo_python_model()

            st.markdown("**Python model source:**")
            st.code(result["source_code"], language="python")

            if result["metadata"]:
                st.markdown(f"**Model:** `{result['metadata']['name']}` "
                           f"(kind: `{result['metadata']['kind']}`)")
                st.markdown("**Schema** (declared in the `@model` decorator):")
                import pandas as pd
                col_df = pd.DataFrame([
                    {"column": k, "type": v}
                    for k, v in result["metadata"]["columns"].items()
                ])
                st.dataframe(col_df, use_container_width=True, hide_index=True)

            if result["results"] and "error" not in result["results"][0]:
                st.markdown("**Live results** (computed by the Python model):")
                import pandas as pd
                st.dataframe(pd.DataFrame(result["results"]), use_container_width=True, hide_index=True)

    # --- Feature 6: Change Categorization ---
    with st.expander("6. Automatic Change Categorization", expanded=False):
        st.info("**dbt** treats every change the same — full rebuild. "
                "**SQLMesh** automatically categorizes changes to minimize unnecessary work.")

        st.markdown("""
**How it works:**
- When you modify a model, SQLMesh analyzes the change
- It assigns a category that determines what needs to be recomputed
- Downstream models are only rebuilt if the change is BREAKING
- Metadata-only changes trigger zero recomputation
""")

        result = demo_change_categories()
        import pandas as pd
        cat_df = pd.DataFrame(result["categories"])
        cat_df = cat_df.rename(columns={
            "name": "Category",
            "description": "What it means",
            "example": "Example",
            "dbt_equivalent": "dbt behavior",
        })
        st.dataframe(cat_df, use_container_width=True, hide_index=True)

        st.markdown("""
**Interview talking point:** *"SQLMesh's change categorization is like having a smart CI
system for your data pipeline. It understands the semantic impact of every change, so you
never waste compute rebuilding models that weren't affected. dbt rebuilds everything
downstream regardless — at scale, that's a massive cost difference."*
""")

# --- Tab 1: Ask a Question ---
with tab_ask:
    st.subheader("Natural Language to SQL")
    question = st.text_input(
        "Ask a question about your data:",
        placeholder="e.g. What is total revenue by market segment?",
    )

    if question:
        with st.spinner("Generating SQL..."):
            result = generate_query(question)

        st.code(result["sql"], language="sql")

        if st.button("Execute Query", key="exec"):
            with st.spinner("Running..."):
                try:
                    data = execute_query(result["sql"])
                    import pandas as pd
                    df = pd.DataFrame(data["rows"])
                    st.dataframe(df, use_container_width=True)
                    st.caption(f"{data['row_count']} rows in {data['elapsed_ms']}ms")
                except Exception as e:
                    st.error(f"Query error: {e}")

# --- Tab 2: Plan Explorer ---
with tab_plan:
    st.subheader("Plan Diff Explainer")
    env = st.text_input("Environment:", value="dev")

    if st.button("Analyze Plan", key="plan"):
        with st.spinner("Running sqlmesh plan..."):
            try:
                result = explain_plan(environment=env)
                if not result["has_changes"]:
                    st.info(result["explanation"])
                else:
                    if result.get("added"):
                        st.success(f"New models: {', '.join(result['added'])}")
                    if result.get("removed"):
                        st.warning(f"Removed: {', '.join(result['removed'])}")
                    if result.get("modified"):
                        st.info(f"Modified: {', '.join(result['modified'])}")
                    st.markdown("### Impact Analysis")
                    st.markdown(result["explanation"])
            except Exception as e:
                st.error(f"Plan error: {e}")

# --- Tab 3: Lineage Explorer ---
with tab_lineage:
    st.subheader("Data Lineage")

    model_names = [m["name"] for m in info["models"]]
    selected_model = st.selectbox("Select model:", model_names, key="lin_model")

    col1, col2 = st.columns(2)

    with col1:
        if st.button("Explain Model Lineage", key="explain_lin"):
            with st.spinner("Analyzing..."):
                try:
                    explanation = explain_lineage(selected_model)
                    st.markdown(explanation)
                except Exception as e:
                    st.error(f"Lineage error: {e}")

    with col2:
        # Column-level lineage
        model_info = next((m for m in info["models"] if m["name"] == selected_model), None)
        if model_info and model_info["columns"]:
            col_names = [c["name"] for c in model_info["columns"]]
            selected_col = st.selectbox("Select column:", col_names, key="lin_col")

            if st.button("Trace Column", key="trace_col"):
                with st.spinner("Tracing..."):
                    try:
                        result = get_column_lineage(selected_model, selected_col)
                        if "error" in result:
                            st.error(result["error"])
                        elif not result["upstream"]:
                            st.info("Source column — no upstream dependencies.")
                        else:
                            st.markdown(f"**{selected_model}.{selected_col}** comes from:")
                            for upstream, cols in result["upstream"].items():
                                st.markdown(f"- `{upstream}`: {', '.join(cols)}")
                    except Exception as e:
                        st.error(f"Column lineage error: {e}")

    # Model dependency graph
    with st.expander("Full Dependency Graph", expanded=False):
        graph = get_model_lineage()
        for model, deps in sorted(graph.items()):
            if deps:
                st.text(f"{model} <- {', '.join(deps)}")
            else:
                st.text(f"{model} (source)")

# --- Tab 4: Model Generator ---
with tab_generate:
    st.subheader("AI Model Generator")
    description = st.text_area(
        "Describe the model you want:",
        placeholder="e.g. Aggregate monthly revenue by region with year-over-year growth",
    )

    if st.button("Generate Model", key="gen"):
        if not description:
            st.warning("Enter a description first.")
        else:
            with st.spinner("Generating..."):
                try:
                    result = generate_model(description)
                    st.code(result["model_sql"], language="sql")
                    st.caption(f"Suggested file: {result['suggested_filename']}")

                    if st.button("Save to Project", key="save_model"):
                        path = save_model(
                            result["model_sql"], result["suggested_filename"]
                        )
                        st.success(f"Saved to {path}")
                except Exception as e:
                    st.error(f"Generation error: {e}")
