-- =====================================================================
-- 05_spc.sql  -  p-chart (statistical process control) inputs
--
-- A p-chart tracks the share of defective units per day. The centre line
-- (p-bar) and 3-sigma limits come from a baseline period when the process was
-- known to be stable (Sep 7 - Oct 18, the first six weeks). Later days are
-- judged against those fixed limits. Because the number of boards changes
-- from day to day, each day gets its own limits:
--     UCL = p-bar + 3 * sqrt(p-bar * (1 - p-bar) / n)
--     LCL = max(0, p-bar - 3 * sqrt(p-bar * (1 - p-bar) / n))
-- Out-of-control rules used: a point above the UCL (rule 1), or
-- 8 days in a row above the centre line (rule 2, a sustained shift).
-- =====================================================================

-- name: spc_aoi_sb300
WITH daily AS (
    SELECT production_date,
           COUNT(*)              AS n,
           SUM(1 - first_pass)   AS defectives
    FROM unit_station
    WHERE station = 'AOI' AND product_code = 'SB-300'
    GROUP BY production_date
),
baseline AS (
    SELECT 1.0 * SUM(defectives) / SUM(n) AS p_bar
    FROM daily
    WHERE production_date < '2026-10-19'
),
limits AS (
    SELECT d.production_date, d.n, d.defectives,
           1.0 * d.defectives / d.n                                        AS p,
           b.p_bar,
           b.p_bar + 3 * SQRT(b.p_bar * (1 - b.p_bar) / d.n)               AS ucl,
           MAX(0, b.p_bar - 3 * SQRT(b.p_bar * (1 - b.p_bar) / d.n))       AS lcl
    FROM daily AS d CROSS JOIN baseline AS b
),
flagged AS (
    SELECT *,
           CASE WHEN p > p_bar THEN 1 ELSE 0 END AS above_centre,
           -- running count of consecutive days above the centre line
           SUM(CASE WHEN p > p_bar THEN 0 ELSE 1 END)
               OVER (ORDER BY production_date ROWS UNBOUNDED PRECEDING) AS run_group
    FROM limits
),
runs AS (
    SELECT *,
           SUM(above_centre) OVER (PARTITION BY run_group ORDER BY production_date
                                   ROWS UNBOUNDED PRECEDING) AS days_above_in_a_row
    FROM flagged
)
SELECT
    production_date,
    n,
    defectives,
    ROUND(p, 4)       AS p,
    ROUND(p_bar, 4)   AS p_bar,
    ROUND(ucl, 4)     AS ucl,
    ROUND(lcl, 4)     AS lcl,
    CASE WHEN p > ucl THEN 1 ELSE 0 END                   AS rule1_above_ucl,
    CASE WHEN days_above_in_a_row >= 8 THEN 1 ELSE 0 END  AS rule2_run_of_8
FROM runs
ORDER BY production_date;

-- name: spc_aoi_sb300_bridges
-- Same chart, counting only solder-bridge defects, to confirm the cause.
WITH daily AS (
    SELECT production_date,
           COUNT(*)                                           AS n,
           SUM(CASE WHEN first_defect = 'SOLDER_BRIDGE' THEN 1 ELSE 0 END) AS bridges
    FROM unit_station
    WHERE station = 'AOI' AND product_code = 'SB-300'
    GROUP BY production_date
)
SELECT production_date, n, bridges, ROUND(1.0 * bridges / n, 4) AS bridge_rate
FROM daily
ORDER BY production_date;
