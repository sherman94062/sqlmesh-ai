MODEL (
  name tpch.seed_orders,
  kind SEED (
    path '../../seeds/orders.csv'
  ),
  grain order_id,
  description 'TPC-H order data with customer foreign key'
);
