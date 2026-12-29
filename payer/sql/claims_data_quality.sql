-- Keep the denominator on every row. An empty population has no percentage.
SELECT snapshot_id,rule_code,population,affected,denominator,
       cast(try_divide(affected,denominator) AS DECIMAL(20,10)) AS rate,severity
FROM quality_counts
