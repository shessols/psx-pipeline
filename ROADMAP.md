# Roadmap

Small, real improvements, roughly one focused commit each, in the order planned.
Each item stands on its own, so they can be done one at a time.

## Data and transforms
- [x] 1. Add a 20-day and 50-day moving average view in Snowflake (`V_MOVING_AVERAGES`), plus the same metric in Python (`moving_averages.csv`).
- [x] 2. Add 52-week high/low columns to `V_LATEST_CLOSE`, plus the same in Python (`latest_snapshot.csv`).
- [x] 3. Flag a day's close that moves more than PSX's daily price limit (10% or Rs 1) from the previous close (`exceeds_price_limit`). Flagged rather than rejected, since these days are usually splits or bonus shares.
- [ ] 4. Expand `data/reference/symbols.csv` from 10 to the full KSE-30 list.
- [x] 5. Add a sector-level daily return view (`V_SECTOR_RETURNS`, weighted by value traded), plus `sector_returns.csv`.
- [ ] 6. Pull the KSE-100 index level as its own series and compare stocks against it.
- [ ] 7. Add a `--symbols` CLI flag to override `PSX_SYMBOLS` for one run.
- [ ] 8. Add a `--backfill START END` CLI option that loops months safely.
- [ ] 9. Skip PSX public holidays (calendar file) so missing days are not flagged as gaps.
- [ ] 10. Add a gap check: warn when a symbol has no row for a trading day.

## Engineering quality
- [ ] 11. Add type checking with mypy to CI.
- [ ] 12. Add test coverage reporting (pytest-cov) and a coverage badge.
- [ ] 13. Add a `Makefile` with `install`, `test`, `lint`, `run` targets.
- [ ] 14. Add pre-commit hooks for ruff.
- [ ] 15. Write processed files as Parquet instead of CSV.
- [ ] 16. Add structured (JSON) logging with a run id.
- [ ] 17. Add a `Dockerfile` that runs the pipeline in one command.
- [ ] 18. Add a docker-compose file for local Airflow with the DAG mounted.

## Cloud
- [ ] 19. Load to Snowflake from the S3 raw zone with an external stage and `COPY INTO`.
- [ ] 20. Use Snowflake key-pair authentication instead of a password.
- [ ] 21. Add S3 lifecycle rules (raw files to Glacier after 90 days) as a JSON policy file.
- [ ] 22. Add a Terraform module for the S3 bucket and IAM role.
- [ ] 23. Send an Airflow failure alert (email or Slack) from the DAG's `on_failure_callback`.

## Analytics
- [ ] 24. Add a SQL file of example analyst queries (top gainers, most traded, sector heatmap).
- [ ] 25. Add a small Streamlit or Power BI dashboard on top of the Snowflake views.
- [ ] 26. Add a notebook with a volatility and correlation analysis of the KSE-30.

## Done
- [x] Extract from the PSX Data Portal with retries and raw landing (local + S3)
- [x] Transform with 7 data-quality rules, de-duplication and daily returns
- [x] Snowflake star schema and idempotent MERGE loader
- [x] Airflow DAG, CLI, sample data, tests and CI
