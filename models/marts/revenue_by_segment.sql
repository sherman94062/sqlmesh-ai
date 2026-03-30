MODEL (
  name tpch.revenue_by_segment,
  kind FULL,
  grain market_segment,
  description 'Revenue aggregated by customer market segment',
  audits (
    not_null(columns := (market_segment, total_revenue)),
    unique_values(columns := market_segment)
  )
);

SELECT
    c.market_segment,
    SUM(li.extended_price * (1 - li.discount)) AS total_revenue,
    COUNT(DISTINCT o.order_id) AS order_count,
    SUM(li.extended_price * (1 - li.discount)) / NULLIF(COUNT(DISTINCT o.order_id), 0) AS avg_order_value
FROM tpch.stg_lineitem AS li
JOIN tpch.stg_orders AS o
    ON li.order_id = o.order_id
JOIN tpch.stg_customers AS c
    ON o.customer_id = c.customer_id
GROUP BY c.market_segment;
