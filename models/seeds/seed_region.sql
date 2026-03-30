MODEL (
  name tpch.seed_region,
  kind SEED (
    path '../../seeds/region.csv'
  ),
  grain region_id,
  description 'TPC-H region reference data'
);
