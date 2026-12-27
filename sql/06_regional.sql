-- 06. Regional pricing: is the same item dearer in London, and is that true for goods and services alike?
-- Each price is compared with the average (log) price of the same item in the same month across regions.
-- Catalogue / head-office collections (region 1) are left out. 2025 only.

CREATE OR REPLACE TABLE regional_premium AS
WITH base AS (
    SELECT
        q.item_id,
        q.month_id,
        q.region,
        ln(q.price) AS lp
    FROM quotes q
    WHERE q.yr = 2025
      AND q.usable
      AND q.region BETWEEN 2 AND 13
      AND coalesce(q.flag, '') NOT IN ('S', 'R')
),
dev AS (
    SELECT
        *,
        lp - avg(lp) OVER (PARTITION BY item_id, month_id) AS log_dev,
        count(DISTINCT region) OVER (PARTITION BY item_id, month_id) AS n_regions
    FROM base
)
SELECT
    item_id,
    region,
    avg(log_dev) AS log_premium,
    count(*)     AS n
FROM dev
WHERE n_regions >= 10
GROUP BY item_id, region;
