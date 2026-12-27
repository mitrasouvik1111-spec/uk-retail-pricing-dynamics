-- 01. Load every monthly ONS price-quote file into one clean table.
-- The files changed layout over time (ITEM_ID era to CS_ID era, BASE_PRICE to BASE_PRICE_CPI),
-- so they are read with union_by_name and harmonised here.
-- {files} is filled in by run.py with the list of monthly CSVs.

CREATE OR REPLACE TABLE quotes AS
WITH raw AS (
    SELECT *
    FROM read_csv({files}, union_by_name = true, all_varchar = true, header = true)
)
SELECT
    CAST(QUOTE_DATE AS INTEGER)                        AS month_id,
    CAST(QUOTE_DATE AS INTEGER) // 100                 AS yr,
    CAST(QUOTE_DATE AS INTEGER) % 100                  AS mon,
    CAST(CAST(ITEM_ID AS DOUBLE) AS INTEGER)           AS item_id,
    upper(trim(ITEM_DESC))                             AS item_desc,
    CAST(SHOP_CODE AS INTEGER)                         AS shop_code,
    CAST(REGION AS INTEGER)                            AS region,
    CAST(SHOP_TYPE AS INTEGER)                         AS shop_type,
    CAST(STRATUM_CELL AS INTEGER)                      AS stratum_cell,
    CAST(coalesce(BASE_PRICE, BASE_PRICE_CPI) AS DOUBLE) AS base_price,
    CAST(PRICE AS DOUBLE)                              AS price,
    NULLIF(trim(INDICATOR_BOX), '')                    AS flag,
    -- usable = a real observed price that ONS did not exclude
    -- (old files: validity 2 = excluded; new files: validity False)
    lower(trim(VALIDITY)) NOT IN ('2', 'false')
        AND CAST(PRICE AS DOUBLE) > 0                  AS usable
FROM raw
WHERE CAST(QUOTE_DATE AS INTEGER) BETWEEN 201901 AND 202512;
