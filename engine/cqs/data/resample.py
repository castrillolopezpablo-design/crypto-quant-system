"""Construcción de temporalidades superiores sin look-ahead.

Solo se emiten velas cuyo intervalo está completo: una vela de 4 h requiere sus 16 velas de 15 min.
Así un backtest nunca ve una vela agregada que todavía no habría existido.
"""

from __future__ import annotations

import pandas as pd

from cqs.core.ohlcv import empty_ohlcv
from cqs.core.timeframes import Timeframe

_AGG = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}


def resample_ohlcv(df: pd.DataFrame, src: Timeframe, dst: Timeframe) -> pd.DataFrame:
    if dst.delta < src.delta or dst.delta % src.delta != pd.Timedelta(0):
        raise ValueError(f"no se puede agregar {src} a {dst}")
    if df.empty:
        return empty_ohlcv()
    per_bucket = int(dst.delta / src.delta)
    grouped = df.resample(dst.pandas_freq, label="left", closed="left")
    out = grouped.agg(_AGG)
    counts = grouped["close"].count()
    out = out[counts == per_bucket]
    out.index.name = "ts"
    return out.astype("float64")
