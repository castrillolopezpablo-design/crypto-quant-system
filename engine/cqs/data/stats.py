"""Estadísticas descriptivas para la justificación cuantitativa (coste vs. volatilidad)."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from cqs.core.timeframes import Timeframe


@dataclass(frozen=True)
class VolStats:
    timeframe: str
    bars: int
    first: str
    last: str
    std_bar_pct: float  # desviación típica del log-retorno por vela, en %
    median_abs_bar_pct: float
    atr14_median_pct: float  # ATR(14) mediano como % del precio
    annualized_vol_pct: float
    roundtrip_cost_pct: float
    cost_over_std: float
    cost_in_R_2atr: float  # coste ida y vuelta / stop de 2 ATR

    def as_dict(self) -> dict[str, float | int | str]:
        return asdict(self)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def vol_stats(df: pd.DataFrame, tf: Timeframe, roundtrip_cost_pct: float) -> VolStats:
    lr = np.log(df["close"]).diff().dropna()
    std = float(lr.std()) * 100
    atr_pct = float((atr(df) / df["close"]).median()) * 100
    bars_per_year = 365 * 86400 / tf.seconds
    return VolStats(
        timeframe=tf.value,
        bars=len(df),
        first=str(df.index[0]),
        last=str(df.index[-1]),
        std_bar_pct=round(std, 4),
        median_abs_bar_pct=round(float(lr.abs().median()) * 100, 4),
        atr14_median_pct=round(atr_pct, 4),
        annualized_vol_pct=round(std * math.sqrt(bars_per_year), 2),
        roundtrip_cost_pct=roundtrip_cost_pct,
        cost_over_std=round(roundtrip_cost_pct / std, 3) if std else float("nan"),
        cost_in_R_2atr=round(roundtrip_cost_pct / (2 * atr_pct), 3) if atr_pct else float("nan"),
    )
