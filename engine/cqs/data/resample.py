"""Construcción de temporalidades superiores sin look-ahead.

- La última vela agregada solo se emite si su intervalo ha terminado: un backtest nunca ve una
  vela que todavía no habría existido.
- Una vela agregada exige una cobertura mínima de velas base (por defecto 75 %). Los huecos cortos
  por mantenimiento del exchange (p. ej. 2 h un domingo de madrugada) no eliminan el día entero;
  los huecos grandes sí.
"""

from __future__ import annotations

import pandas as pd

from cqs.core.ohlcv import empty_ohlcv
from cqs.core.timeframes import Timeframe

_AGG = {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}


def resample_ohlcv(
    df: pd.DataFrame, src: Timeframe, dst: Timeframe, min_coverage: float = 0.75
) -> pd.DataFrame:
    if dst.delta < src.delta or dst.delta % src.delta != pd.Timedelta(0):
        raise ValueError(f"no se puede agregar {src} a {dst}")
    if df.empty:
        return empty_ohlcv()
    per_bucket = int(dst.delta / src.delta)
    grouped = df.resample(dst.pandas_freq, label="left", closed="left")
    out = grouped.agg(_AGG)
    counts = grouped["close"].count()
    out = out[counts >= max(1, int(min_coverage * per_bucket + 1e-9))]
    # El último intervalo debe haber terminado según los datos disponibles.
    last_end = df.index[-1] + src.delta
    out = out[pd.DatetimeIndex(out.index) + dst.delta <= last_end]
    out.index.name = "ts"
    return out.astype("float64")
