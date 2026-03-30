MODEL (
  name tpch.seed_lineitem,
  kind SEED (
    path '../../seeds/lineitem.csv'
  ),
  grain (order_id, line_number),
  description 'TPC-H line item data with pricing and shipping details'
);
