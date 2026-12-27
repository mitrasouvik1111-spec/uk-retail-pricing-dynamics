-- 02. Follow the same product in the same shop from one month to the next.
-- ONS resets each quote's base price every January, so a quote line is identified within a year by
-- item + shop + region + stratum + base price. Lines that are not unique on that key are dropped.

CREATE OR REPLACE TABLE keyed AS
SELECT
    *,
    concat_ws('-', item_id, shop_code, region, stratum_cell, base_price) AS qkey
FROM quotes
QUALIFY count(*) OVER (
    PARTITION BY month_id, item_id, shop_code, region, stratum_cell, base_price
) = 1;

-- One row per quote line per consecutive month pair (Feb..Dec of each year).
CREATE OR REPLACE TABLE transitions AS
SELECT
    c.qkey,
    c.yr,
    c.mon,
    c.month_id,
    c.item_id,
    c.shop_type,
    c.region,
    p.price  AS prev_price,
    c.price  AS price,
    p.flag   AS prev_flag,
    c.flag   AS flag,
    CASE WHEN p.price > 0 AND c.price > 0 THEN ln(c.price / p.price) END AS dlog,
    CASE
        WHEN NOT (p.usable AND c.usable)              THEN 'unusable'
        WHEN c.flag IN ('C', 'N', 'W', 'T', 'M', 'P') THEN 'replacement'
        WHEN c.flag = 'S' AND p.flag = 'S'            THEN 'sale_continues'
        WHEN c.flag = 'S'                             THEN 'sale_starts'
        WHEN c.flag = 'R' OR p.flag = 'S'             THEN 'sale_ends'
        ELSE 'regular'
    END AS kind
FROM keyed c
JOIN keyed p
  ON c.qkey = p.qkey
 AND c.yr   = p.yr
 AND c.mon  = p.mon + 1;

-- A regular price change = same product, no sale either side, price moved by at least 1p.
CREATE OR REPLACE VIEW regular AS
SELECT
    *,
    abs(price - prev_price) >= 0.005 AS changed,
    price - prev_price >=  0.005     AS went_up,
    price - prev_price <= -0.005     AS went_down
FROM transitions
WHERE kind = 'regular';
