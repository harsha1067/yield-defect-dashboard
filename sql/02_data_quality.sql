-- =====================================================================
-- 02_data_quality.sql  -  what the cleaning step found and fixed
-- Each "-- name:" block is run by src/run_sql.py and saved to results/<name>.csv
-- =====================================================================

-- name: data_quality_log
SELECT 'Raw test records'                          AS check_name,
       COUNT(*)                                    AS rows_found,
       'Starting point'                            AS action
FROM raw_test_results
UNION ALL
SELECT 'Duplicate rows from logger re-sends',
       (SELECT COUNT(*) FROM raw_test_results) - (SELECT COUNT(*) FROM stg_all_tests),
       'Removed (same board, station, tester, time and result)'
UNION ALL
SELECT 'Station names with wrong case or spaces',
       COUNT(*), 'Trimmed and upper-cased'
FROM raw_test_results WHERE station <> UPPER(TRIM(station))
UNION ALL
SELECT 'Timestamps in MM/DD/YYYY format (tester FCT-02)',
       COUNT(*), 'Converted to ISO YYYY-MM-DD HH:MM:SS'
FROM raw_test_results WHERE test_ts LIKE '__/__/____ %'
UNION ALL
SELECT 'Result written as P/F or Pass/Fail',
       COUNT(*), 'Mapped to PASS / FAIL'
FROM raw_test_results WHERE result NOT IN ('PASS', 'FAIL')
UNION ALL
SELECT 'Defect codes written as words',
       COUNT(*), 'Mapped to the standard code'
FROM raw_test_results
WHERE defect_code IS NOT NULL AND defect_code <> UPPER(REPLACE(TRIM(defect_code), ' ', '_'))
UNION ALL
SELECT 'Failures with no defect code',
       COUNT(*), 'Kept, coded NOT_RECORDED'
FROM stg_all_tests WHERE result = 'FAIL' AND defect_code = 'NOT_RECORDED'
UNION ALL
SELECT 'Lower-case serial numbers',
       COUNT(*), 'Upper-cased so they join to the units table'
FROM raw_test_results WHERE serial_number <> UPPER(serial_number)
UNION ALL
SELECT 'Golden-board fixture checks mixed in with production',
       COUNT(*), 'Moved to stg_golden_checks, left out of yield'
FROM stg_all_tests WHERE serial_number LIKE 'GOLDEN-%'
UNION ALL
SELECT 'Clean production test records',
       COUNT(*), 'Used for all analysis'
FROM stg_test_results;

-- name: data_quality_assertions
-- Every row should show 0. The runner stops if one does not.
SELECT 'Tests with an unknown result'         AS assertion, COUNT(*) AS bad_rows
FROM stg_test_results WHERE result IS NULL
UNION ALL
SELECT 'Tests at an unknown station', COUNT(*)
FROM stg_test_results WHERE station_seq IS NULL
UNION ALL
SELECT 'Defect codes not in the defect list', COUNT(*)
FROM stg_test_results AS t
LEFT JOIN raw_defect_codes AS d ON d.defect_code = t.defect_code
WHERE t.result = 'FAIL' AND t.defect_code <> 'NOT_RECORDED' AND d.defect_code IS NULL
UNION ALL
SELECT 'Timestamps that did not parse', COUNT(*)
FROM stg_test_results WHERE datetime(test_ts) IS NULL
UNION ALL
SELECT 'Non-golden serials missing from units', COUNT(*)
FROM stg_all_tests AS t
LEFT JOIN raw_units AS u ON u.serial_number = t.serial_number
WHERE u.serial_number IS NULL AND t.serial_number NOT LIKE 'GOLDEN-%'
UNION ALL
SELECT 'Boards tested at a station after being scrapped earlier', COUNT(*)
FROM unit_station AS later
JOIN unit_station AS earlier
  ON earlier.serial_number = later.serial_number
 AND earlier.station_seq < later.station_seq
WHERE earlier.final_pass = 0;
