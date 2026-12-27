-- 04. How often and how much regular prices change.
-- Average monthly log price change = (share rising x average rise) - (share falling x average fall),
-- so inflation can come from MORE price changes (frequency) or BIGGER ones (size).

CREATE OR REPLACE TABLE dynamics_monthly AS
SELECT
    month_id,
    yr,
    mon,
    count(*)                                         AS n_pairs,
    avg(changed::INT)                                AS freq_change,
    avg(went_up::INT)                                AS freq_up,
    avg(went_down::INT)                              AS freq_down,
    avg(CASE WHEN went_up   THEN dlog END)           AS avg_rise,
    avg(CASE WHEN went_down THEN -dlog END)          AS avg_fall,
    avg(dlog)                                        AS avg_dlog
FROM regular
GROUP BY ALL
ORDER BY month_id;

CREATE OR REPLACE TABLE dynamics_yearly AS
SELECT
    yr,
    sum(n_pairs)                                       AS n_pairs,
    sum(freq_up   * n_pairs) / sum(n_pairs)            AS freq_up,
    sum(freq_down * n_pairs) / sum(n_pairs)            AS freq_down,
    sum(avg_rise * freq_up * n_pairs) / sum(freq_up * n_pairs)       AS avg_rise,
    sum(avg_fall * freq_down * n_pairs) / sum(freq_down * n_pairs)   AS avg_fall,
    sum(avg_dlog * n_pairs) / sum(n_pairs)             AS avg_dlog
FROM dynamics_monthly
GROUP BY yr
ORDER BY yr;

-- Same split for chains vs independents
CREATE OR REPLACE TABLE dynamics_by_shop_type AS
SELECT
    CASE shop_type WHEN 1 THEN 'Chains (10+ shops)' WHEN 2 THEN 'Independents' END AS shop_group,
    yr,
    count(*)            AS n_pairs,
    avg(changed::INT)   AS freq_change,
    avg(went_up::INT)   AS freq_up,
    avg(CASE WHEN went_up THEN dlog END) AS avg_rise
FROM regular
WHERE shop_type IN (1, 2) AND yr <= 2024      -- shop type recoded from Feb 2025
GROUP BY ALL
ORDER BY shop_group, yr;

-- Repricing calendar: share of regular prices rising, by calendar month (Feb-Dec; Dec->Jan is not linkable)
CREATE OR REPLACE TABLE rises_by_calendar_month AS
SELECT
    mon,
    avg(went_up::INT)   AS freq_up,
    avg(went_down::INT) AS freq_down,
    count(*)            AS n_pairs
FROM regular
WHERE yr IN (2021, 2023, 2024, 2025)   -- full-ish years, leaving out the 2022 inflation spike
GROUP BY mon
ORDER BY mon;

-- Which items are repriced most and least often (2023-2025, items with plenty of data)
CREATE OR REPLACE TABLE item_frequency AS
SELECT
    r.item_id,
    any_value(q.item_desc)  AS item_desc,
    count(*)                AS n_pairs,
    avg(r.changed::INT)     AS freq_change,
    avg(CASE WHEN r.went_up THEN r.dlog END) AS avg_rise
FROM regular r
JOIN (SELECT item_id, any_value(item_desc) AS item_desc FROM quotes WHERE yr = 2025 GROUP BY item_id) q
  USING (item_id)
WHERE r.yr BETWEEN 2023 AND 2025
GROUP BY r.item_id
HAVING count(*) >= 1500
ORDER BY freq_change DESC;
