-- =====================================================================
-- 04_defects.sql  -  where the failures come from
-- =====================================================================

-- name: defect_pareto
-- All failed tests, by defect code, with running share (Pareto table).
WITH counts AS (
    SELECT t.defect_code,
           COALESCE(d.category, 'Not recorded') AS category,
           COUNT(*)                             AS failures
    FROM stg_test_results AS t
    LEFT JOIN raw_defect_codes AS d ON d.defect_code = t.defect_code
    WHERE t.result = 'FAIL'
    GROUP BY t.defect_code, d.category
)
SELECT
    defect_code,
    category,
    failures,
    ROUND(1.0 * failures / SUM(failures) OVER (), 4)                       AS share,
    ROUND(1.0 * SUM(failures) OVER (ORDER BY failures DESC, defect_code
                                    ROWS UNBOUNDED PRECEDING)
              / SUM(failures) OVER (), 4)                                  AS cumulative_share
FROM counts
ORDER BY failures DESC, defect_code;

-- name: defects_by_station_product
SELECT
    station,
    product_code,
    defect_code,
    COUNT(*) AS failures
FROM stg_test_results
WHERE result = 'FAIL'
GROUP BY station, product_code, defect_code
ORDER BY station, product_code, failures DESC;

-- name: ict_fixture_retest
-- A failure that passes on a retest within 30 minutes almost certainly had
-- no repair (a rework takes longer), so the test, not the board, was wrong.
-- This data has no repair log, so 30 minutes is the stated assumption.
WITH ordered AS (
    SELECT
        serial_number, tester_id, test_ts, result,
        CASE WHEN production_date >= '2026-11-02' THEN 'From Nov 2' ELSE 'Before Nov 2' END AS period,
        LEAD(result)  OVER (PARTITION BY serial_number ORDER BY attempt_no) AS next_result,
        LEAD(test_ts) OVER (PARTITION BY serial_number ORDER BY attempt_no) AS next_ts
    FROM stg_test_results
    WHERE station = 'ICT'
)
SELECT
    tester_id                                       AS fixture,
    period,
    COUNT(*)                                        AS tests,
    SUM(result = 'FAIL')                            AS failures,
    ROUND(1.0 * SUM(result = 'FAIL') / COUNT(*), 4) AS fail_rate,
    SUM(result = 'FAIL' AND next_result = 'PASS'
        AND (julianday(next_ts) - julianday(test_ts)) * 24 * 60 <= 30) AS quick_retest_passes,
    ROUND(1.0 * SUM(result = 'FAIL' AND next_result = 'PASS'
                    AND (julianday(next_ts) - julianday(test_ts)) * 24 * 60 <= 30)
              / NULLIF(SUM(result = 'FAIL'), 0), 4)  AS no_fault_found_share
FROM ordered
GROUP BY tester_id, period
ORDER BY period DESC, tester_id;

-- name: ict_fixture_daily
SELECT
    production_date,
    tester_id                                       AS fixture,
    COUNT(*)                                        AS tests,
    ROUND(1.0 * SUM(result = 'FAIL') / COUNT(*), 4) AS fail_rate
FROM stg_test_results
WHERE station = 'ICT'
GROUP BY production_date, tester_id
ORDER BY production_date, tester_id;

-- name: golden_board_failures
-- A known-good board should never fail. Any row here is a fixture warning.
SELECT production_date, shift, tester_id, defect_code
FROM stg_golden_checks
WHERE result = 'FAIL'
ORDER BY test_ts;
