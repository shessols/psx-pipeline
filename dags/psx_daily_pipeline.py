"""Airflow DAG: PSX end-of-day prices -> S3 (raw) -> Snowflake.

PSX regular trading ends around 15:30 PKT (10:30 UTC), Monday to Friday.
The DAG runs at 12:00 UTC on weekdays to give the portal time to publish.

Set PSX_SOURCE=sample in the Airflow environment to run without network access.
"""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow.decorators import dag, task

DEFAULT_ARGS = {
    "owner": "data-eng",
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
}


@dag(
    dag_id="psx_daily_pipeline",
    schedule="0 12 * * 1-5",
    start_date=pendulum.datetime(2026, 12, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    tags=["psx", "snowflake", "s3"],
    doc_md=__doc__,
)
def psx_daily_pipeline():
    @task
    def extract(ds: str | None = None) -> str:
        from psx_pipeline.config import Settings
        from psx_pipeline.pipeline import run_extract

        source = os.getenv("PSX_SOURCE", "psx")
        return str(run_extract(Settings(), pendulum.parse(ds).date(), source=source, months=1))

    @task
    def transform(raw_path: str) -> str:
        from psx_pipeline.pipeline import run_transform

        return str(run_transform(Path(raw_path)))

    @task
    def load(prices_path: str) -> int:
        from psx_pipeline.pipeline import run_load

        return run_load(Path(prices_path))

    load(transform(extract()))


psx_daily_pipeline()
