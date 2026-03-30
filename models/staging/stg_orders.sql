MODEL (
  name tpch.stg_orders,
  kind VIEW,
  grain order_id,
  description 'Staged order data with typed columns'
);

SELECT
    order_id,
    customer_id,
    order_status,
    CAST(total_price AS DECIMAL(15, 2)) AS total_price,
    CAST(order_date AS DATE) AS order_date
FROM tpch.seed_orders;
