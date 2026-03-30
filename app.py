"""Streamlit UI for the SQLMesh AI Assistant."""

from dotenv import load_dotenv

load_dotenv()

import pandas as pd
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
from agent.question_suggester import suggest_questions
from agent.query_validator import validate_query

st.set_page_config(page_title="SQLMesh AI Assistant", layout="wide")

# --- Enable LLM debug by default ---
if "llm_debug_init" not in st.session_state:
    set_debug(True)
    st.session_state.llm_debug_init = True

# --- Page definitions with descriptions ---
PAGES = {
    "Architecture": "How the system is built — data pipeline, AI components, and data quality",
    "SQLMesh Features": "Interactive demos of what makes SQLMesh different from dbt",
    "Ask a Question": "Ask questions in plain English — AI converts them to SQL and runs them",
    "Plan Explorer": "See what sqlmesh plan will change and get an AI-powered impact analysis",
    "Lineage Explorer": "Trace any column back to its source — model and column-level lineage",
    "Model Generator": "Describe a new model in English and AI generates the SQLMesh SQL file",
}

# --- Sidebar Navigation ---
with st.sidebar:
    st.title("SQLMesh AI")
    st.caption("PostgreSQL (localhost)")

    page = st.radio(
        "Navigate",
        list(PAGES.keys()),
        captions=list(PAGES.values()),
        label_visibility="collapsed",
    )

    st.divider()

    # Project stats
    try:
        info = introspect_project()
        col1, col2 = st.columns(2)
        col1.metric("Models", info["model_count"])
        total_cols = sum(len(m["columns"]) for m in info["models"])
        col2.metric("Columns", total_cols)

        with st.expander("Model list"):
            for m in info["models"]:
                st.markdown(f"**{m['name']}** `{m['kind']}`")
                if m["description"]:
                    st.caption(m["description"])
    except Exception as e:
        st.error(f"Could not load project: {e}")
        st.stop()

    st.divider()
    st.caption("LLM debug logging is enabled. All Claude API calls "
               "are logged to the terminal with full prompts, tokens, and timing.")


# =====================================================================
# PAGES
# =====================================================================

# --- Architecture ---
if page == "Architecture":
    st.header("System Architecture")
    st.info("A visual overview of how this application is built — from raw CSV files "
            "through the SQLMesh transformation pipeline into PostgreSQL, and how the "
            "AI agent layer sits on top to provide natural language access, lineage "
            "tracing, and automated model generation.")

    st.subheader("Data Pipeline")
    st.markdown("""
Raw CSV files flow through three transformation layers managed by SQLMesh,
then get materialized into PostgreSQL.
""")

    st.code("""
  CSV Seeds                Staging (VIEWs)            Marts (TABLEs)
  ─────────                ───────────────            ──────────────
  region.csv    ──► seed_region    ──► stg_region   ─┐
  nation.csv    ──► seed_nation    ──► stg_nations  ─┤ (joins region)
                                                     │
  customer.csv  ──► seed_customers ──► stg_customers─┤
                                                     ├──► revenue_by_segment
  orders.csv    ──► seed_orders    ──► stg_orders   ─┤
                                                     ├──► orders_by_region
  lineitem.csv  ──► seed_lineitem  ──► stg_lineitem ─┤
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

    st.subheader("AI Architecture")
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

    st.subheader("What each component does")

    CARD_CSS = """
    <style>
    .component-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid #2a2a4a;
        border-radius: 10px;
        padding: 16px 18px;
        margin-bottom: 10px;
    }
    .component-card .comp-name {
        color: #4ade80;
        font-family: 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace;
        font-size: 0.9em;
        background: rgba(74, 222, 128, 0.1);
        padding: 2px 8px;
        border-radius: 4px;
        display: inline-block;
        margin-bottom: 6px;
    }
    .component-card .comp-desc {
        color: #e2e8f0;
        font-size: 0.9em;
        line-height: 1.4;
    }
    .section-header {
        color: #94a3b8;
        font-size: 0.8em;
        text-transform: uppercase;
        letter-spacing: 1.5px;
        margin-bottom: 12px;
        padding-bottom: 8px;
        border-bottom: 1px solid #2a2a4a;
    }
    </style>
    """
    st.markdown(CARD_CSS, unsafe_allow_html=True)

    def render_card(name: str, desc: str) -> str:
        return f"""<div class="component-card">
            <span class="comp-name">{name}</span>
            <div class="comp-desc">{desc}</div>
        </div>"""

    col1, col2 = st.columns(2)

    with col1:
        st.markdown('<div class="section-header">SQLMesh Side</div>', unsafe_allow_html=True)
        cards = [
            ("config.yaml", "Defines the database connection (PostgreSQL) and model defaults"),
            ("Context API", "Python object that loads all models, columns, types, dependencies, and lineage in one call"),
            ("plan", "Compares current models vs. deployed state, produces diffs with change categorization"),
            ("fetchdf(sql)", "Executes SQL and returns a pandas DataFrame — no connection management needed"),
            ("Column lineage engine", "Parses SQL to trace each column back to its source — no LLM needed, zero cost"),
            ("Audits", "Data quality checks (<code>not_null</code>, <code>unique_values</code>, custom SQL) that run automatically on every plan apply"),
        ]
        st.markdown("".join(render_card(n, d) for n, d in cards), unsafe_allow_html=True)

    with col2:
        st.markdown('<div class="section-header">AI Agent Side</div>', unsafe_allow_html=True)
        cards = [
            ("introspection.py", "Reads SQLMesh Context, formats schema for LLM prompts"),
            ("query_generator.py", "Sends schema + question to Claude, gets back SQL"),
            ("executor.py", "Validates SQL is SELECT-only, runs it, formats results"),
            ("lineage.py", "Column tracing (no LLM) + model lineage explanation (LLM)"),
            ("plan_explainer.py", "Runs <code>sqlmesh plan</code>, sends diffs to Claude for plain-English explanation"),
            ("model_generator.py", "Sends schema + description to Claude, gets back a complete <code>.sql</code> model file"),
            ("llm_logger.py", "Transparent logging of all LLM calls — prompts, tokens, and timing"),
        ]
        st.markdown("".join(render_card(n, d) for n, d in cards), unsafe_allow_html=True)

    st.subheader("Data Quality")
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


# --- SQLMesh Features ---
elif page == "SQLMesh Features":
    st.header("SQLMesh Features Showcase")
    st.info("Interactive, runnable demos of the six features that differentiate SQLMesh "
            "from dbt. Each section includes an explanation, a live demo button, and a "
            "dbt comparison — designed to be walked through in a technical interview. "
            "Click any button to see real SQLMesh API calls execute against your PostgreSQL database.")

    # --- Feature 1: Plan/Apply ---
    st.subheader("1. Plan/Apply with Diffs")
    st.info("**dbt** just runs transformations blindly. **SQLMesh** shows you exactly "
            "what will change before applying — like `terraform plan` for data.")

    st.markdown("""
**The problem with dbt's approach:**
When you run `dbt run`, every model in your project (or selection) is rebuilt immediately.
There's no preview, no diff, no confirmation step. If your change has an unintended
side effect — a broken JOIN, a dropped column that downstream models depend on — you
find out *after* the damage is done, often in production.

**How SQLMesh solves this:**
- **`sqlmesh plan`** compares your current model SQL against what's already deployed
- It generates a **unified diff** for every changed model — just like `git diff`, but for SQL transformations
- It identifies which downstream models are **directly** vs **indirectly** affected
- It classifies each change as **breaking** or **non-breaking** (see section 6 below)
- **Nothing executes until you explicitly approve** — you can review the full blast radius first

**The workflow:**
```
Edit model SQL  →  sqlmesh plan  →  Review diffs  →  Approve  →  Only changed models execute
```

Compare this to dbt:
```
Edit model SQL  →  dbt run  →  Everything rebuilds  →  Hope nothing broke
```

**Why this matters at scale:** A data platform with hundreds of models and multiple
contributors needs guardrails. The plan/apply pattern prevents cascading failures,
reduces wasted compute (unchanged models are skipped entirely), and gives data engineers
the same confidence that infrastructure engineers get from `terraform plan`.
""")

    if st.button("Run Plan Diff Demo", key="demo_plan"):
        with st.spinner("Running sqlmesh plan..."):
            result = demo_plan_diff()

        # Show what happened behind the scenes
        if result.get("steps"):
            st.markdown("#### Behind the Scenes")
            st.markdown("Here are the SQLMesh Python API calls that were executed:")
            for i, step in enumerate(result["steps"], 1):
                st.code(step["call"], language="python")
                st.caption(f"Step {i}: {step['description']}")

        st.markdown("---")
        st.markdown("#### Result")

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

    st.divider()

    # --- Feature 2: Column-Level Lineage ---
    st.subheader("2. Column-Level Lineage (Free, Built-In)")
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

    st.divider()

    # --- Feature 3: Virtual Environments ---
    st.subheader("3. Virtual Environments (Zero-Copy)")
    st.info("**dbt** uses git branches + full rebuilds per environment. "
            "**SQLMesh** environments are virtual — promoting dev to prod is just a pointer swap.")

    st.markdown("""
**How it works:**
- SQLMesh stores model outputs in **physical snapshot tables** with hash suffixes
- Each environment (dev, staging, prod) is a set of **views** pointing to snapshots
- Promoting from dev to prod just updates which snapshots the prod views point to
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

        st.markdown("---")
        st.markdown("#### What SQLMesh creates in PostgreSQL")
        st.markdown("""
If you look at this database in DBeaver or `psql`, you'll see several schemas
that SQLMesh created. Here's what each one is for:
""")

        schema_explanations = {
            "public": ("Default PostgreSQL schema", "Empty — SQLMesh doesn't use it"),
            "sqlmesh": ("SQLMesh metadata / state store", "Tracks snapshots, environments, intervals, and versions. This is how SQLMesh knows what's deployed and what needs to change."),
            "sqlmesh__tpch": ("Physical snapshot tables", "The actual data lives here. Tables have hash suffixes (e.g. `tpch__revenue_by_segment__3189498112`) so multiple versions can coexist safely."),
            "tpch": ("Virtual layer — prod environment", "Contains only **views** that point to the physical snapshot tables. This is what your queries hit. When you promote a change, these view pointers get updated."),
            "tpch__dev": ("Virtual layer — dev environment", "Same structure as `tpch`, but for the dev environment. Points to the **same physical tables** — no data duplication."),
        }

        for schema, (role, detail) in schema_explanations.items():
            st.markdown(f"**`{schema}`** — {role}")
            st.caption(detail)

        if result.get("schema_info"):
            st.markdown("**Live object counts from PostgreSQL:**")
            df = pd.DataFrame(result["schema_info"])
            st.dataframe(df, use_container_width=True, hide_index=True)

        if result.get("metadata_tables"):
            st.markdown("**SQLMesh metadata tables** (in `sqlmesh` schema):")
            for t in result["metadata_tables"]:
                descriptions = {
                    "_snapshots": "Stores every model version (SQL hash, schema, kind)",
                    "_environments": "Maps environment names to their snapshot versions",
                    "_intervals": "Tracks which time ranges have been processed (for incremental models)",
                    "_versions": "SQLMesh schema version for migrations",
                    "_environment_statements": "SQL statements needed to update environment views",
                    "_auto_restatements": "Tracks automatic data restatement requests",
                }
                desc = descriptions.get(t, "")
                st.markdown(f"- `{t}` — {desc}" if desc else f"- `{t}`")

        if result.get("physical_tables"):
            st.markdown("---")
            st.markdown("**Physical snapshot tables** (shared across all environments):")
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
        st.markdown("""
**Interview talking point:** *"Those extra schemas aren't clutter — they're SQLMesh's
secret weapon. The physical/virtual separation is what makes zero-copy environment
promotion possible. dbt writes directly to target schemas, so every environment
needs its own full copy of the data."*
""")

    st.divider()

    # --- Feature 4: Incremental by Time Range ---
    st.subheader("4. Smart Incremental by Time Range")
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
            st.dataframe(pd.DataFrame(result["sample_data"]), use_container_width=True, hide_index=True)

    st.divider()

    # --- Feature 5: Python Models ---
    st.subheader("5. First-Class Python Models")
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
            col_df = pd.DataFrame([
                {"column": k, "type": v}
                for k, v in result["metadata"]["columns"].items()
            ])
            st.dataframe(col_df, use_container_width=True, hide_index=True)

        if result["results"] and "error" not in result["results"][0]:
            st.markdown("**Live results** (computed by the Python model):")
            st.dataframe(pd.DataFrame(result["results"]), use_container_width=True, hide_index=True)

    st.divider()

    # --- Feature 6: Change Categorization ---
    st.subheader("6. Automatic Change Categorization")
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


# --- Ask a Question ---
elif page == "Ask a Question":
    st.header("Natural Language to SQL")
    st.info("Type a question in plain English and the AI converts it to SQL using your "
            "model schema as context, then executes it against PostgreSQL. You can also "
            "click **Suggest interesting questions** to have the AI analyze your actual "
            "data and surface non-obvious insights worth exploring.")

    # Suggested questions
    if st.button("Suggest interesting questions", key="suggest"):
        with st.spinner("Analyzing your data for interesting questions..."):
            suggestions = suggest_questions()
        if suggestions:
            st.session_state["suggestions"] = suggestions

    if st.session_state.get("suggestions"):
        st.markdown("**Questions worth exploring** (AI-generated from your actual data):")
        selected = None
        for i, q in enumerate(st.session_state["suggestions"]):
            if st.button(q, key=f"suggestion_{i}"):
                selected = q
        if selected:
            st.session_state["selected_question"] = selected

    question = st.text_input(
        "Ask a question about your data:",
        value=st.session_state.get("selected_question", ""),
        placeholder="e.g. What is total revenue by market segment?",
    )

    if question:
        with st.spinner("Generating SQL..."):
            result = generate_query(question)
        st.session_state["last_sql"] = result["sql"]
        st.session_state["last_question"] = question

        st.code(result["sql"], language="sql")

        exec_col, validate_col = st.columns(2)

        with exec_col:
            if st.button("Execute Query", key="exec"):
                with st.spinner("Running..."):
                    try:
                        data = execute_query(result["sql"])
                        st.session_state["last_results"] = data
                        df = pd.DataFrame(data["rows"])
                        st.dataframe(df, use_container_width=True)
                        st.caption(f"{data['row_count']} rows in {data['elapsed_ms']}ms")
                    except Exception as e:
                        st.error(f"Query error: {e}")

        with validate_col:
            if st.button("Validate Results", key="validate"):
                with st.spinner("Running validation checks..."):
                    validation = validate_query(
                        result["sql"], question
                    )

                st.markdown("#### Validation Report")

                for check in validation["checks"]:
                    icon = {"pass": "✅", "warn": "⚠️", "fail": "❌", "info": "ℹ️"}.get(
                        check["status"], "•"
                    )
                    st.markdown(f"{icon} **{check['name']}** — {check['detail']}")

                # Cross-check query
                cross = validation.get("cross_check")
                if cross:
                    st.markdown("---")
                    st.markdown("#### AI Cross-Check")
                    st.markdown(f"**What it checks:** {cross.get('what_it_checks', '')}")
                    st.markdown(f"**How to compare:** {cross.get('how_to_compare', '')}")

                    verification_sql = cross.get("verification_sql", "")
                    if verification_sql:
                        st.code(verification_sql, language="sql")

                        if st.button("Run verification query", key="run_cross"):
                            with st.spinner("Running..."):
                                try:
                                    vdata = execute_query(verification_sql)
                                    vdf = pd.DataFrame(vdata["rows"])
                                    st.dataframe(vdf, use_container_width=True)
                                    st.caption(
                                        f"{vdata['row_count']} rows in {vdata['elapsed_ms']}ms"
                                    )
                                except Exception as e:
                                    st.error(f"Verification query error: {e}")


# --- Plan Explorer ---
elif page == "Plan Explorer":
    st.header("Plan Diff Explainer")
    st.info("Runs `sqlmesh plan` against an environment and uses AI to explain the "
            "impact of any pending changes in plain English — what models are affected, "
            "what data will change, and what risks to watch for. If there are no pending "
            "changes, it confirms that your environment is up to date.")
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


# --- Lineage Explorer ---
elif page == "Lineage Explorer":
    st.header("Data Lineage")
    st.info("Explore how data flows through your models. **Explain Model Lineage** uses "
            "AI to describe a model's upstream dependencies in plain English. "
            "**Trace Column** uses SQLMesh's built-in SQL parser (no AI, no cost) to show "
            "exactly which source columns feed into any column in any model.")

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

    with st.expander("Full Dependency Graph", expanded=False):
        graph = get_model_lineage()
        for model, deps in sorted(graph.items()):
            if deps:
                st.text(f"{model} <- {', '.join(deps)}")
            else:
                st.text(f"{model} (source)")


# --- Model Generator ---
elif page == "Model Generator":
    st.header("AI Model Generator")
    st.info("Describe a new SQLMesh model in plain English and the AI generates a "
            "complete `.sql` file — including the MODEL block, grain, audits, and the "
            "SELECT query. It uses your existing schema as context so it only references "
            "tables and columns that actually exist. Review the output and optionally "
            "save it directly to the project.")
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
