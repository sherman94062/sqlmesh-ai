MODEL (
  name tpch.orders_by_region,
  kind FULL,
  grain region_name,
  description 'Order volume and revenue aggregated by geographic region',
  audits (
    not_null(columns := (region_name, total_revenue, order_count))
  )
);

SELECT
    n.region_name,
    COUNT(DISTINCT o.order_id) AS order_count,
    COUNT(DISTINCT o.customer_id) AS customer_count,
    SUM(o.total_price) AS total_revenue,
    SUM(o.total_price) / NULLIF(COUNT(DISTINCT o.order_id), 0) AS avg_order_value
FROM tpch.stg_orders AS o
JOIN tpch.stg_customers AS c
    ON o.customer_id = c.customer_id
JOIN tpch.stg_nations AS n
    ON c.nation_id = n.nation_id
GROUP BY n.region_name;
