MODEL (
  name tpch.stg_customers,
  kind VIEW,
  grain customer_id,
  description 'Staged customer data with clean types'
);

SELECT
    customer_id,
    customer_name,
    nation_id,
    market_segment,
    CAST(account_balance AS DECIMAL(15, 2)) AS account_balance
FROM tpch.seed_customers;
