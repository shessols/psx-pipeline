"""Runtime settings, read from environment variables (and a local .env if present)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:  # python-dotenv is optional at runtime
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

DEFAULT_BASE_URL = "https://dps.psx.com.pk"
DEFAULT_SYMBOLS = "OGDC,PPL,HBL,MCB,LUCK,ENGRO,FFC,HUBC,SYS,TRG"


def _symbols_from_env() -> list[str]:
    raw = os.getenv("PSX_SYMBOLS", DEFAULT_SYMBOLS)
    return [s.strip().upper() for s in raw.split(",") if s.strip()]


@dataclass(frozen=True)
class Settings:
    base_url: str = field(
        default_factory=lambda: os.getenv("PSX_BASE_URL", "https://dps.psx.com.pk")
    )
    symbols: list[str] = field(default_factory=_symbols_from_env)
    request_timeout: int = field(
        default_factory=lambda: int(os.getenv("PSX_REQUEST_TIMEOUT", "20"))
    )
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", "data")))
    s3_bucket: str | None = field(default_factory=lambda: os.getenv("S3_BUCKET") or None)
    s3_prefix: str = field(default_factory=lambda: os.getenv("S3_PREFIX", "psx/raw"))

    @property
    def landing_dir(self) -> Path:
        return self.data_dir / "landing"

    @property
    def processed_dir(self) -> Path:
        return self.data_dir / "processed"


def snowflake_params() -> dict[str, str]:
    """Connection params for snowflake.connector.connect(). Raises if any are missing."""
    keys = {
        "account": "SNOWFLAKE_ACCOUNT",
        "user": "SNOWFLAKE_USER",
        "password": "SNOWFLAKE_PASSWORD",
        "role": "SNOWFLAKE_ROLE",
        "warehouse": "SNOWFLAKE_WAREHOUSE",
        "database": "SNOWFLAKE_DATABASE",
        "schema": "SNOWFLAKE_SCHEMA",
    }
    params = {k: os.getenv(env, "") for k, env in keys.items()}
    missing = [keys[k] for k, v in params.items() if not v]
    if missing:
        raise RuntimeError(f"Missing Snowflake settings: {', '.join(missing)}")
    return params
