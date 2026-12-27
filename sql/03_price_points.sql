-- 03. Price points: how prices end, and what happens to a charm price when it goes up.
-- Shop-type comparisons use 2019-2024 only: from February 2025 ONS recoded shop type for unstratified items.

CREATE OR REPLACE VIEW endings AS
WITH p AS (
    SELECT
        yr,
        shop_type,
        item_id,
        price,
        CAST(round(price * 100) AS BIGINT) % 100 AS pence,
        CAST(floor(price + 0.001) AS BIGINT)     AS pounds
    FROM quotes
    WHERE usable AND coalesce(flag, '') NOT IN ('S')
)
SELECT
    *,
    CASE
        WHEN pence IN (99, 95)                 THEN 'Charm pence (.99/.95)'
        WHEN pence = 0 AND pounds % 10 = 9     THEN 'Charm pounds (£9, £49, £199)'
        WHEN pence = 0                         THEN 'Round pounds (£10, £25)'
        WHEN pence = 50                        THEN 'Half pound (.50)'
        ELSE 'Other pence'
    END AS ending,
    CASE
        WHEN price < 5   THEN '1. Under £5'
        WHEN price < 20  THEN '2. £5-£20'
        WHEN price < 100 THEN '3. £20-£100'
        ELSE '4. £100+'
    END AS band
FROM p;

-- (a) ending mix for chains vs independents, by price band
CREATE OR REPLACE TABLE endings_by_shop_type AS
SELECT
    CASE shop_type WHEN 1 THEN 'Chains (10+ shops)' WHEN 2 THEN 'Independents' END AS shop_group,
    band,
    ending,
    count(*) AS n,
    count(*) / sum(count(*)) OVER (PARTITION BY shop_type, band) AS share
FROM endings
WHERE shop_type IN (1, 2) AND yr <= 2024
GROUP BY shop_type, band, ending
ORDER BY shop_group, band, n DESC;

-- (b) ending mix by year (did inflation push retailers off charm prices?)
CREATE OR REPLACE TABLE endings_by_year AS
SELECT
    yr,
    ending,
    count(*) / sum(count(*)) OVER (PARTITION BY yr) AS share
FROM endings
GROUP BY yr, ending
ORDER BY yr, ending;

-- (c) when a .99 price goes up, where does it land, and how big is the jump?
CREATE OR REPLACE TABLE charm_price_increases AS
WITH ups AS (
    SELECT
        prev_price,
        price,
        CAST(round(prev_price * 100) AS BIGINT) % 100 AS prev_pence,
        CAST(round(price * 100) AS BIGINT) % 100      AS new_pence
    FROM regular
    WHERE went_up
),
labelled AS (
    SELECT
        *,
        CASE WHEN prev_pence = 99 THEN 'was .99' ELSE 'was other' END AS before,
        CASE WHEN new_pence = 99 THEN 'still .99'
             WHEN new_pence = 0  THEN 'moved to .00'
             WHEN new_pence IN (49, 50) THEN 'moved to .49/.50'
             ELSE 'other ending' END AS after
    FROM ups
)
SELECT
    before,
    after,
    count(*) AS n,
    count(*) / sum(count(*)) OVER (PARTITION BY before) AS share,
    median(price - prev_price)     AS median_step_gbp,
    median(ln(price / prev_price)) AS median_dlog,
    median(prev_price)             AS median_old_price
FROM labelled
GROUP BY before, after
ORDER BY before, n DESC;

-- (d) size of price rises: .99 -> .99 vs everything else, within the same price band
CREATE OR REPLACE TABLE rise_size_by_ending AS
SELECT
    CASE WHEN prev_price < 5 THEN '1. Under £5' WHEN prev_price < 20 THEN '2. £5-£20'
         WHEN prev_price < 100 THEN '3. £20-£100' ELSE '4. £100+' END AS band,
    CASE WHEN CAST(round(prev_price * 100) AS BIGINT) % 100 = 99
          AND CAST(round(price * 100) AS BIGINT) % 100 = 99 THEN '.99 kept'
         ELSE 'all other rises' END AS kind,
    count(*)        AS n,
    median(dlog)    AS median_rise
FROM regular
WHERE went_up
GROUP BY ALL
ORDER BY band, kind;
