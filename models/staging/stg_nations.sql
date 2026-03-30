MODEL (
  name tpch.stg_nations,
  kind VIEW,
  grain nation_id,
  description 'Staged nation data joined with region name'
);

SELECT
    n.nation_id,
    n.nation_name,
    n.region_id,
    r.region_name
FROM tpch.seed_nation AS n
JOIN tpch.stg_region AS r
    ON n.region_id = r.region_id;
