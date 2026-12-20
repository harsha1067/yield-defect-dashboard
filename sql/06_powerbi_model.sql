-- =====================================================================
-- 06_powerbi_model.sql  -  star schema for the Power BI report
-- src/export_powerbi.py runs each "-- name:" query and writes
-- powerbi/data/<name>.csv.
--
--   fact_unit_station  one row per board per station   (yield measures)
--   fact_test          one row per test                (defect measures)
--   dim_date, dim_station, dim_product, dim_defect, dim_shift
-- =====================================================================

-- name: fact_unit_station
SELECT
    serial_number,
    product_code,
    work_order,
    station,
    production_date AS date,
    shift,
    first_tester    AS tester_id,
    attempts,
    first_pass,
    final_pass,
    COALESCE(first_defect, '') AS first_defect_code
FROM unit_station;

-- name: fact_test
-- quick_retest_pass = 1 when a failure passed on its next try within
-- 30 minutes (too quick for a repair, so the test was probably wrong).
WITH ordered AS (
    SELECT
        t.*,
        LEAD(result)  OVER (PARTITION BY serial_number, station ORDER BY attempt_no) AS next_result,
        LEAD(test_ts) OVER (PARTITION BY serial_number, station ORDER BY attempt_no) AS next_ts
    FROM stg_test_results AS t
)
SELECT
    record_id,
    serial_number,
    product_code,
    station,
    tester_id,
    test_ts,
    production_date AS date,
    shift,
    attempt_no,
    result,
    COALESCE(defect_code, '') AS defect_code,
    CASE WHEN result = 'FAIL' AND next_result = 'PASS'
              AND (julianday(next_ts) - julianday(test_ts)) * 24 * 60 <= 30
         THEN 1 ELSE 0 END AS quick_retest_pass
FROM ordered;

-- name: dim_date
-- A full calendar, built with a recursive CTE, so days with no
-- production (Sundays) still exist in the date table.
WITH RECURSIVE days(d) AS (
    SELECT MIN(production_date) FROM unit_station
    UNION ALL
    SELECT date(d, '+1 day') FROM days
    WHERE d < (SELECT MAX(production_date) FROM unit_station)
)
SELECT
    d                                                   AS date,
    date(d, '-' || ((CAST(strftime('%w', d) AS INTEGER) + 6) % 7) || ' days') AS week_start,
    strftime('%Y-%m', d)                                AS year_month,
    CASE CAST(strftime('%w', d) AS INTEGER)
        WHEN 0 THEN 'Sun' WHEN 1 THEN 'Mon' WHEN 2 THEN 'Tue' WHEN 3 THEN 'Wed'
        WHEN 4 THEN 'Thu' WHEN 5 THEN 'Fri' ELSE 'Sat' END AS day_name,
    CASE WHEN d < '2026-10-19' THEN 'Baseline' ELSE 'Monitoring' END AS spc_period
FROM days;

-- name: dim_station
SELECT 'SPI' AS station, 1 AS station_seq, 'Solder paste inspection' AS station_name
UNION ALL SELECT 'AOI', 2, 'Automated optical inspection'
UNION ALL SELECT 'ICT', 3, 'In-circuit test'
UNION ALL SELECT 'FCT', 4, 'Functional test';

-- name: dim_product
SELECT product_code, product_name,
       CAST(layer_count AS INTEGER) AS layer_count,
       CAST(component_count AS INTEGER) AS component_count
FROM raw_products;

-- name: dim_defect
SELECT defect_code, description, category, station AS usual_station
FROM raw_defect_codes
UNION ALL
SELECT 'NOT_RECORDED', 'Failure logged with no defect code', 'Not recorded', NULL;

-- name: dim_shift
SELECT 'Day' AS shift, 1 AS shift_seq, '06:00-14:00' AS hours
UNION ALL SELECT 'Swing', 2, '14:00-22:00'
UNION ALL SELECT 'Night', 3, '22:00-06:00';
