MODEL (
  name tpch.customer_lifetime_value,
  kind FULL,
  grain customer_id,
  description 'Per-customer lifetime value with order history metrics',
  audits (
    not_null(columns := (customer_id, total_revenue)),
    unique_values(columns := customer_id)
  )
);

SELECT
    c.customer_id,
    c.customer_name,
    c.market_segment,
    n.nation_name,
    n.region_name,
    SUM(li.extended_price * (1 - li.discount)) AS total_revenue,
    COUNT(DISTINCT o.order_id) AS order_count,
    MIN(o.order_date) AS first_order_date,
    MAX(o.order_date) AS last_order_date
FROM tpch.stg_customers AS c
JOIN tpch.stg_orders AS o
    ON c.customer_id = o.customer_id
JOIN tpch.stg_lineitem AS li
    ON o.order_id = li.order_id
JOIN tpch.stg_nations AS n
    ON c.nation_id = n.nation_id
GROUP BY
    c.customer_id,
    c.customer_name,
    c.market_segment,
    n.nation_name,
    n.region_name;
