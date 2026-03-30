MODEL (
  name tpch.daily_revenue,
  kind INCREMENTAL_BY_TIME_RANGE (
    time_column order_date
  ),
  grain order_date,
  start '1992-01-01',
  description 'Daily revenue aggregation - demonstrates incremental by time range',
  audits (
    not_null(columns := (order_date, total_revenue))
  )
);

SELECT
    o.order_date,
    COUNT(DISTINCT o.order_id) AS order_count,
    SUM(o.total_price) AS total_revenue
FROM tpch.stg_orders AS o
WHERE o.order_date BETWEEN @start_date AND @end_date
GROUP BY o.order_date;
