# SQLMesh AI Assistant — Walkthrough

A step-by-step guide to setting up, using, and understanding the SQLMesh AI Assistant.

## Table of Contents

1. [Introduction](#introduction)
2. [Prerequisites](#prerequisites)
3. [Setup](#setup)
4. [Understanding the SQLMesh Project](#understanding-the-sqlmesh-project)
5. [Using the CLI](#using-the-cli)
6. [Using the Streamlit UI](#using-the-streamlit-ui)
7. [How the Agent Works](#how-the-agent-works)
8. [SQLMesh vs. dbt — Key Differences](#sqlmesh-vs-dbt--key-differences)
9. [Extending the Project](#extending-the-project)

---

## Introduction

### What is this project?

This project pairs **SQLMesh** (a next-generation SQL transformation framework) with **Claude** to create an AI assistant that can:

- **Answer questions in plain English** — "What is total revenue by region?" becomes executable SQL
- **Trace column-level lineage** — "Where does `total_revenue` come from?" answered automatically
- **Explain plan diffs** — "What will this change break?" before you apply
- **Generate new models** — Describe what you want, get a working SQLMesh model

### Why SQLMesh + AI?

| SQLMesh Feature | AI Integration |
|---|---|
| Python Context API | Agent reads all models/columns/lineage programmatically — no manifest parsing |
| Column-level lineage | Trace any column to its source, automatically (dbt requires paid Cloud for this) |
| Plan/apply with diffs | AI explains impact before you apply changes |
| DuckDB support | Fully self-contained demo — no database server to install |
| Python-native models | AI can generate SQL or Python models |

---

## Prerequisites

### Required Software

```bash
python --version    # 3.10+ required
```

That's it. No PostgreSQL, no external database. DuckDB runs in-process.

### Anthropic API Key

Required for LLM features (NL-to-SQL, lineage explanation, plan explainer, model generator).
Not required for introspection, column lineage tracing, or query execution.

```bash
# Get a key at https://console.anthropic.com/
export ANTHROPIC_API_KEY=sk-ant-...
```

---

## Setup

### Step 1: Create the virtual environment

```bash
cd SQLMesh-AI
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Step 2: Configure your API key

```bash
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY
```

### Step 3: Initialize the SQLMesh project

```bash
sqlmesh plan --auto-apply
```

You should see output like:

```
[1/1] tpch.seed_customers    [insert seed file]
[1/1] tpch.seed_lineitem     [insert seed file]
...
[1/1] tpch.revenue_by_segment   [full refresh, audits passed 2]
[1/1] tpch.orders_by_region     [full refresh, audits passed 1]
[1/1] tpch.customer_lifetime_value [full refresh, audits passed 2]

Executing model batches ━━━━━━━━━━━━━━━ 100.0% • 13/13
```

All 13 models built, all audits passed. A `db.db` DuckDB file is created in the project root.

### Step 4: Verify the data

```bash
sqlmesh fetchdf "SELECT * FROM tpch.revenue_by_segment ORDER BY total_revenue DESC"
```

Expected output:

```
  market_segment  total_revenue  order_count  avg_order_value
0     AUTOMOBILE      667096.19            9     74121.799
1       BUILDING      666557.62            7     95222.518
2      HOUSEHOLD      449057.24            5     89811.447
3      FURNITURE      399026.37            7     57003.768
4      MACHINERY      225396.35            2    112698.174
```

---

## Understanding the SQLMesh Project

### Data Flow

```
CSV Seeds → Seed Models → Staging Views → Mart Tables
```

### Model Layers

**Seeds** (`models/seeds/`) — Load raw CSV files into DuckDB:

| Model | Rows | Description |
|---|---|---|
| `tpch.seed_region` | 5 | Geographic regions (Africa, America, Asia, Europe, Middle East) |
| `tpch.seed_nation` | 25 | Countries with region foreign keys |
| `tpch.seed_customers` | 20 | Customers across 5 market segments |
| `tpch.seed_orders` | 30 | Orders with dates and statuses |
| `tpch.seed_lineitem` | 60 | Line items with pricing and shipping |

**Staging** (`models/staging/`) — Clean types and column names (VIEW kind, zero storage cost):

| Model | Description |
|---|---|
| `tpch.stg_region` | Region reference |
| `tpch.stg_nations` | Nations joined with region name |
| `tpch.stg_customers` | Customers with typed account_balance |
| `tpch.stg_orders` | Orders with typed dates and prices |
| `tpch.stg_lineitem` | Line items with typed decimals |

**Marts** (`models/marts/`) — Business-facing aggregates (FULL kind, materialized):

| Model | Grain | Description |
|---|---|---|
| `tpch.revenue_by_segment` | market_segment | Revenue, order count, avg order value by segment |
| `tpch.orders_by_region` | region_name | Order volume and revenue by geographic region |
| `tpch.customer_lifetime_value` | customer_id | Per-customer revenue, order history, geography |

### Audits

Built-in audits run automatically during `sqlmesh plan --auto-apply`:

- **`not_null`** — Key columns cannot be null (inline in model definitions)
- **`unique_values`** — Grain columns must be unique (inline)
- **`assert_positive_revenue`** — Custom audit: revenue values are non-negative (`audits/`)
- **`assert_valid_dates`** — Custom audit: order dates within expected range (`audits/`)

### Key SQLMesh Concepts

**No Jinja, no `ref()`**: SQLMesh parses your SQL directly. Write `FROM tpch.stg_orders` instead of `{{ ref('stg_orders') }}`. Dependencies are detected automatically.

**Kind = Materialization**: `SEED` loads CSVs, `VIEW` creates views, `FULL` creates tables that are fully refreshed. (SQLMesh also supports `INCREMENTAL_BY_TIME_RANGE` and `SCD_TYPE_2` for production use.)

**Plan/Apply**: Unlike dbt's `dbt run`, SQLMesh separates planning from execution. `sqlmesh plan` shows you what will change; `--auto-apply` applies it. Without `--auto-apply`, you review the diff first.

---

## Using the CLI

```bash
python -m agent.cli
```

### Ask a natural language question

```
sqlmesh-ai> Which region has the most orders?

Generating SQL...

  SQL: SELECT region_name, order_count FROM tpch.orders_by_region ORDER BY order_count DESC LIMIT 1

Execute? [Y/n] y

region_name | order_count
------------+------------
AMERICA     | 10

(1 rows, 5ms)
```

### List all models

```
sqlmesh-ai> /models

13 models in project 'tpch':

  tpch.customer_lifetime_value  kind=FULL    cols=9  deps=4
    Per-customer lifetime value with order history metrics
  tpch.orders_by_region         kind=FULL    cols=5  deps=3
    Order volume and revenue aggregated by geographic region
  ...
```

### Trace column-level lineage

```
sqlmesh-ai> /column revenue_by_segment total_revenue

Tracing tpch.revenue_by_segment.total_revenue...

  tpch.revenue_by_segment.total_revenue comes from:
    tpch.stg_lineitem: discount, extended_price
```

This is SQLMesh's killer feature — automatic column-level lineage with no additional configuration.

### Explain model lineage (AI-powered)

```
sqlmesh-ai> /lineage revenue_by_segment

Analyzing lineage for tpch.revenue_by_segment...

  The revenue_by_segment model aggregates revenue data by customer market
  segment. It joins three staging models:
  - stg_lineitem provides the raw pricing (extended_price, discount)
  - stg_orders links line items to customers via order_id
  - stg_customers provides the market_segment classification
  ...
```

### Explain plan changes (AI-powered)

```
sqlmesh-ai> /plan dev

Analyzing plan for environment 'dev'...
```

This runs `sqlmesh plan` programmatically, collects any model diffs, and asks Claude to explain the impact in plain English — including downstream effects and risks.

### Generate a new model (AI-powered)

```
sqlmesh-ai> /generate Monthly revenue by region with month-over-month growth rate

Generating model...

Suggested file: models/marts/monthly_revenue_by_region.sql

MODEL (
  name tpch.monthly_revenue_by_region,
  kind FULL,
  grain (region_name, order_month),
  ...
);

Save this model? [y/N]
```

### Show full schema context

```
sqlmesh-ai> /context
```

Prints the complete schema (all models, columns, types, descriptions) that gets sent to Claude as context for query generation.

---

## Using the Streamlit UI

```bash
streamlit run app.py
```

The UI has four tabs:

1. **Ask a Question** — Type a question, see the generated SQL, execute it, view results as a table
2. **Plan Explorer** — Click "Analyze Plan" to see pending changes explained in plain English
3. **Lineage Explorer** — Select a model and column from dropdowns; trace lineage or get AI explanation
4. **Model Generator** — Describe a model, generate it, optionally save to the project

The sidebar shows project stats (model count, column count) and an expandable list of all models.

---

## How the Agent Works

### Architecture

```
User Input
    │
    ▼
CLI / Streamlit  ──────────────────────────────────────────────┐
    │                                                           │
    ├─── NL question ──► query_generator.py ──► Claude ──► SQL │
    │                         │                                 │
    │                    introspection.py                       │
    │                    (schema context)                       │
    │                         │                                 │
    │                    SQLMesh Context API                    │
    │                         │                                 │
    ├─── /column ──────► lineage.py ──► sqlmesh.core.lineage   │
    │                                                           │
    ├─── /plan ────────► plan_explainer.py ──► ctx.plan() ──►  │
    │                    Claude (explain diff)                  │
    │                                                           │
    ├─── /generate ────► model_generator.py ──► Claude ──► .sql│
    │                                                           │
    └─── Execute SQL ──► executor.py ──► ctx.fetchdf(sql)      │
                                              │                 │
                                           DuckDB              │
                                                               │
                                          ◄────────────────────┘
```

### Key design decisions

**SQLMesh Context API, not file parsing**: The dbt approach requires parsing `manifest.json` and `semantic_manifest.json`. SQLMesh exposes everything through `Context(paths=".")` — models, columns, types, descriptions, dependencies, lineage. One object, full access.

**Column lineage via `sqlmesh.core.lineage.lineage()`**: This function takes a column name and model object, returns a `Node` tree where each node's `.downstream` children point to the upstream source columns. We walk this tree to build the `model -> [columns]` mapping.

**DuckDB via `ctx.fetchdf()`**: No connection string, no database URL, no driver management. The SQLMesh context handles all of it. `fetchdf()` returns a pandas DataFrame.

**SELECT-only validation**: The executor regex-checks for forbidden keywords (INSERT, DROP, etc.) before executing. Defense in depth — DuckDB file permissions also help, but the app-level check is explicit.

---

## SQLMesh vs. dbt — Key Differences

For readers familiar with dbt, here's how the concepts map:

| Concept | dbt | SQLMesh |
|---|---|---|
| Config | `dbt_project.yml` + `profiles.yml` | `config.yaml` |
| References | `{{ ref('model') }}` Jinja | `tpch.model` (plain SQL, auto-detected) |
| Materialization | `materialized='table'` in config | `kind FULL` in MODEL block |
| Seeds | `dbt seed` from CSV | `kind SEED(path='...')` in MODEL block |
| Tests | YAML-defined tests | `audits` in MODEL block + standalone audit SQL |
| Lineage | Model-level in manifest; column-level in dbt Cloud only | Model + column-level built-in, free, via Python API |
| Execution model | `dbt run` rebuilds everything | `sqlmesh plan` shows diff, only rebuilds what changed |
| Environments | git branches + targets | Virtual environments (zero-copy, same warehouse) |
| Introspection | Parse `target/manifest.json` | `Context.models` Python API |
| Query execution | Direct DB connection (psycopg2, etc.) | `Context.fetchdf(sql)` |

---

## Extending the Project

### Add a new model manually

Create a file in `models/marts/`:

```sql
MODEL (
  name tpch.my_new_model,
  kind FULL,
  grain <grain_column>,
  description 'What this model does',
  audits (
    not_null(columns := (<key_columns>))
  )
);

SELECT ...
FROM tpch.stg_orders AS o
JOIN tpch.stg_customers AS c ON o.customer_id = c.customer_id
GROUP BY ...;
```

Then apply: `sqlmesh plan --auto-apply`

### Add a new model with AI

```
sqlmesh-ai> /generate Top 5 customers by revenue in each region
```

Review the output, save it, then run `sqlmesh plan --auto-apply`.

### Use incremental models

For production-scale data, replace `kind FULL` with:

```sql
MODEL (
  name tpch.incremental_orders,
  kind INCREMENTAL_BY_TIME_RANGE (
    time_column order_date
  ),
  ...
);
```

SQLMesh will only process new time ranges on subsequent runs.

### Connect to a real warehouse

Edit `config.yaml` to point at PostgreSQL, Snowflake, BigQuery, Databricks, or any supported engine:

```yaml
gateways:
  prod:
    connection:
      type: postgres
      host: localhost
      port: 5432
      database: analytics
      user: ${PGUSER}
      password: ${PGPASSWORD}
```

The agent code requires no changes — the Context API abstracts the engine.
