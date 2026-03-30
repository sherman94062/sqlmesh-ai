MODEL (
  name tpch.seed_nation,
  kind SEED (
    path '../../seeds/nation.csv'
  ),
  grain nation_id,
  description 'TPC-H nation reference data with region foreign key'
);
