MODEL (
  name tpch.stg_region,
  kind VIEW,
  grain region_id,
  description 'Staged region reference data'
);

SELECT
    region_id,
    region_name
FROM tpch.seed_region;
