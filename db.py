from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import quote_plus

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


def build_engine() -> Engine:
    url = (
        f"mysql+pymysql://{config.user}:{quote_plus(config.password)}"
        f"@{config.host}:{config.port}/{config.database}?charset=utf8mb4"
    )
    return create_engine(url, pool_pre_ping=True, future=True)