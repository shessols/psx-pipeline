USE SCHEMA PSX.MARTS;

-- Latest close per symbol, with sector and the 52-week range.
-- The range uses daily HIGH/LOW over the 365 days ending on the symbol's latest trade date
-- (same rule as psx_pipeline.analytics.latest_snapshot).
CREATE OR REPLACE VIEW V_LATEST_CLOSE AS
WITH latest AS (
    SELECT SYMBOL, TRADE_DATE, CLOSE, DAILY_RETURN_PCT, VOLUME
    FROM FCT_DAILY_PRICE
    QUALIFY ROW_NUMBER() OVER (PARTITION BY SYMBOL ORDER BY TRADE_DATE DESC) = 1
),
year_range AS (
    SELECT f.SYMBOL, MAX(f.HIGH) AS HIGH_52W, MIN(f.LOW) AS LOW_52W, COUNT(*) AS DAYS_IN_WINDOW
    FROM FCT_DAILY_PRICE f
    JOIN latest l
      ON l.SYMBOL = f.SYMBOL
     AND f.TRADE_DATE > DATEADD(YEAR, -1, l.TRADE_DATE)
     AND f.TRADE_DATE <= l.TRADE_DATE
    GROUP BY f.SYMBOL
)
SELECT
    l.SYMBOL,
    d.COMPANY_NAME,
    d.SECTOR,
    l.TRADE_DATE,
    l.CLOSE,
    l.DAILY_RETURN_PCT,
    l.VOLUME,
    y.HIGH_52W,
    y.LOW_52W,
    y.DAYS_IN_WINDOW,
    ROUND((1 - l.CLOSE / NULLIF(y.HIGH_52W, 0)) * 100, 4) AS PCT_BELOW_52W_HIGH,
    ROUND((l.CLOSE / NULLIF(y.LOW_52W, 0) - 1) * 100, 4) AS PCT_ABOVE_52W_LOW
FROM latest l
LEFT JOIN year_range y ON y.SYMBOL = l.SYMBOL
LEFT JOIN DIM_SYMBOL d ON d.SYMBOL = l.SYMBOL;

-- 20- and 50-trading-day simple moving averages of close per symbol.
-- An average stays NULL until the symbol has the full window of days
-- (same rule as psx_pipeline.analytics.moving_averages).
CREATE OR REPLACE VIEW V_MOVING_AVERAGES AS
WITH w AS (
    SELECT
        SYMBOL,
        TRADE_DATE,
        CLOSE,
        AVG(CLOSE) OVER (PARTITION BY SYMBOL ORDER BY TRADE_DATE
                         ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS AVG_20,
        COUNT(CLOSE) OVER (PARTITION BY SYMBOL ORDER BY TRADE_DATE
                           ROWS BETWEEN 19 PRECEDING AND CURRENT ROW) AS N_20,
        AVG(CLOSE) OVER (PARTITION BY SYMBOL ORDER BY TRADE_DATE
                         ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS AVG_50,
        COUNT(CLOSE) OVER (PARTITION BY SYMBOL ORDER BY TRADE_DATE
                           ROWS BETWEEN 49 PRECEDING AND CURRENT ROW) AS N_50
    FROM FCT_DAILY_PRICE
)
SELECT
    SYMBOL,
    TRADE_DATE,
    CLOSE,
    IFF(N_20 = 20, ROUND(AVG_20, 4), NULL) AS MA_20,
    IFF(N_50 = 50, ROUND(AVG_50, 4), NULL) AS MA_50,
    ROUND((CLOSE / NULLIF(MA_20, 0) - 1) * 100, 4) AS CLOSE_VS_MA_20_PCT
FROM w;

-- Daily return per sector: simple average and weighted by value traded (CLOSE x VOLUME).
-- Days beyond the PSX price limit (likely splits) are left out; unmapped symbols go to UNKNOWN.
-- Same rules as psx_pipeline.analytics.sector_returns.
CREATE OR REPLACE VIEW V_SECTOR_RETURNS AS
SELECT
    f.TRADE_DATE,
    COALESCE(d.SECTOR, 'UNKNOWN') AS SECTOR,
    COUNT(DISTINCT f.SYMBOL) AS SYMBOLS,
    COUNT_IF(f.DAILY_RETURN_PCT > 0) AS ADVANCERS,
    COUNT_IF(f.DAILY_RETURN_PCT < 0) AS DECLINERS,
    ROUND(AVG(f.DAILY_RETURN_PCT), 4) AS AVG_RETURN_PCT,
    ROUND(SUM(f.DAILY_RETURN_PCT * f.CLOSE * f.VOLUME) / NULLIF(SUM(f.CLOSE * f.VOLUME), 0), 4)
        AS VALUE_WEIGHTED_RETURN_PCT,
    SUM(f.CLOSE * f.VOLUME) AS VALUE_TRADED
FROM FCT_DAILY_PRICE f
LEFT JOIN DIM_SYMBOL d ON d.SYMBOL = f.SYMBOL
WHERE f.DAILY_RETURN_PCT IS NOT NULL
  AND NOT COALESCE(f.EXCEEDS_PRICE_LIMIT, FALSE)
GROUP BY f.TRADE_DATE, COALESCE(d.SECTOR, 'UNKNOWN');
