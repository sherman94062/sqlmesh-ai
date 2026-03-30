MODEL (
  name tpch.seed_customers,
  kind SEED (
    path '../../seeds/customer.csv'
  ),
  grain customer_id,
  description 'TPC-H customer seed data across market segments'
);
