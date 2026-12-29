-- Migration for tables created before the price-limit flag existed.
-- Safe to run more than once.
USE SCHEMA PSX.MARTS;

ALTER TABLE FCT_DAILY_PRICE ADD COLUMN IF NOT EXISTS EXCEEDS_PRICE_LIMIT BOOLEAN;
