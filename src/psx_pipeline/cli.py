"""Command line entry point.

python -m psx_pipeline.cli run                    # offline, sample data
python -m psx_pipeline.cli run --source psx       # live PSX data
python -m psx_pipeline.cli run --source psx --load   # ...and load to Snowflake
"""

from __future__ import annotations

import argparse
import logging
from datetime import date

from .config import Settings
from .pipeline import run_extract, run_load, run_transform


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="psx-pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="extract -> transform (-> load)")
    run.add_argument("--source", choices=["sample", "psx"], default="sample")
    run.add_argument("--months", type=int, default=1, help="months of history to pull (psx only)")
    run.add_argument("--date", type=date.fromisoformat, default=date.today(), help="run date")
    run.add_argument("--load", action="store_true", help="load into Snowflake")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    settings = Settings()
    raw_path = run_extract(settings, args.date, args.source, args.months)
    prices_path = run_transform(raw_path)
    print(f"Clean prices written to {prices_path}")
    if args.load:
        print(f"Loaded {run_load(prices_path)} rows into Snowflake")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
