"""Almacenamiento local de velas en Parquet (una serie por exchange/símbolo/temporalidad).

PostgreSQL guardará el estado operativo (órdenes, posiciones, decisiones); el histórico de
investigación vive en Parquet porque es más rápido y reproducible para backtesting.
"""

from __future__ import annotations

import os
from pathlib import Path

import pandas as pd

from cqs.core.ohlcv import empty_ohlcv, normalize
from cqs.core.timeframes import Timeframe


class ParquetStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)

    def path(self, exchange: str, symbol: str, tf: Timeframe) -> Path:
        return self.root / exchange / symbol.replace("/", "-") / f"{tf.value}.parquet"

    def load(self, exchange: str, symbol: str, tf: Timeframe) -> pd.DataFrame:
        p = self.path(exchange, symbol, tf)
        if not p.exists():
            return empty_ohlcv()
        return normalize(pd.read_parquet(p))

    def upsert(self, exchange: str, symbol: str, tf: Timeframe, df: pd.DataFrame) -> pd.DataFrame:
        """Fusiona con lo existente (gana el dato nuevo) y escribe de forma atómica."""
        merged = normalize(pd.concat([self.load(exchange, symbol, tf), df]))
        p = self.path(exchange, symbol, tf)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".parquet.tmp")
        merged.to_parquet(tmp)
        os.replace(tmp, p)
        return merged

    def replace(self, exchange: str, symbol: str, tf: Timeframe, df: pd.DataFrame) -> pd.DataFrame:
        """Sustituye la serie completa (para series derivadas que se reconstruyen desde 15m)."""
        out = normalize(df)
        p = self.path(exchange, symbol, tf)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".parquet.tmp")
        out.to_parquet(tmp)
        os.replace(tmp, p)
        return out

    def last_timestamp(self, exchange: str, symbol: str, tf: Timeframe) -> pd.Timestamp | None:
        df = self.load(exchange, symbol, tf)
        return None if df.empty else df.index[-1]
