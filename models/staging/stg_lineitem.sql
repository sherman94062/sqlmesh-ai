MODEL (
  name tpch.stg_lineitem,
  kind VIEW,
  grain (order_id, line_number),
  description 'Staged line item data with typed pricing columns'
);

SELECT
    order_id,
    line_number,
    part_name,
    quantity,
    CAST(extended_price AS DECIMAL(15, 2)) AS extended_price,
    CAST(discount AS DECIMAL(5, 2)) AS discount,
    CAST(tax AS DECIMAL(5, 2)) AS tax,
    CAST(ship_date AS DATE) AS ship_date
FROM tpch.seed_lineitem;
