-- 05. Sales and special offers: how common, how deep, and what the price does afterwards.

CREATE OR REPLACE TABLE sale_incidence_yearly AS
SELECT
    yr,
    avg(coalesce(flag = 'S', false)::INT) AS share_on_sale
FROM quotes
WHERE usable
GROUP BY yr
ORDER BY yr;

-- Depth: sale price vs the regular price the month before
CREATE OR REPLACE TABLE sale_depth AS
SELECT
    item_id,
    yr,
    1 - price / prev_price AS discount
FROM transitions
WHERE kind = 'sale_starts'
  AND coalesce(prev_flag, '') NOT IN ('S', 'R', 'C', 'N', 'W')
  AND price < prev_price;

-- One-month sales: regular in month t-1, on sale in t, back to regular in t+1.
-- Is the price after the sale higher, the same or lower than before it?
CREATE OR REPLACE TABLE post_sale_price AS
SELECT
    CASE
        WHEN a.price >= b.prev_price + 0.005 THEN 'Higher than before the sale'
        WHEN a.price <= b.prev_price - 0.005 THEN 'Lower than before the sale'
        ELSE 'Back to the same price'
    END AS outcome,
    count(*) AS n,
    count(*) / sum(count(*)) OVER () AS share,
    median(CASE WHEN a.price >= b.prev_price + 0.005 THEN ln(a.price / b.prev_price) END) AS median_rise
FROM transitions b                      -- month t-1 -> t (sale starts)
JOIN transitions a                      -- month t -> t+1 (sale ends)
  ON a.qkey = b.qkey AND a.yr = b.yr AND a.mon = b.mon + 1
WHERE b.kind = 'sale_starts'
  AND coalesce(b.prev_flag, '') NOT IN ('S', 'R', 'C', 'N', 'W')
  AND a.kind = 'sale_ends'
  AND coalesce(a.flag, '') NOT IN ('S', 'C', 'N', 'W', 'T', 'M')
GROUP BY 1
ORDER BY n DESC;

-- Benchmark for the above: over a 2-month window with no sale, how often does a price end up higher?
CREATE OR REPLACE TABLE two_month_benchmark AS
SELECT
    avg((r2.price >= r1.prev_price + 0.005)::INT) AS share_higher_after_2m,
    avg((r2.price <= r1.prev_price - 0.005)::INT) AS share_lower_after_2m
FROM regular r1
JOIN regular r2
  ON r2.qkey = r1.qkey AND r2.yr = r1.yr AND r2.mon = r1.mon + 1;
