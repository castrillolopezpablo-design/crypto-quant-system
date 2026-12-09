"""Detector de régimen de mercado determinista.

Clasifica cada vela diaria y decide qué estrategias pueden ABRIR posiciones. Las salidas de las
posiciones abiertas no dependen del régimen.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import pandas as pd

from cqs.indicators import adx, atr, ema, rolling_percentile


class Regime(StrEnum):
    TREND_UP = "trend_up"
    TREND_DOWN = "trend_down"
    RANGE = "range"
    EXTREME_VOL = "extreme_vol"
    UNDEFINED = "undefined"  # transición o datos insuficientes: no se abre nada


ALLOWED: dict[Regime, frozenset[str]] = {
    Regime.TREND_UP: frozenset({"trend", "breakout"}),
    Regime.RANGE: frozenset({"mean_reversion", "breakout"}),
    Regime.TREND_DOWN: frozenset(),
    Regime.EXTREME_VOL: frozenset(),
    Regime.UNDEFINED: frozenset(),
}


@dataclass(frozen=True)
class RegimeParams:
    fast: int = 50
    slow: int = 200
    adx_n: int = 14
    adx_trend: float = 25.0
    adx_range: float = 20.0
    vol_lookback: int = 365
    vol_extreme_pct: float = 95.0


def classify(daily: pd.DataFrame, p: RegimeParams | None = None) -> pd.Series:
    p = p or RegimeParams()
    f, s = ema(daily["close"], p.fast), ema(daily["close"], p.slow)
    a = adx(daily, p.adx_n)
    vol_pct = rolling_percentile(atr(daily, 14) / daily["close"], p.vol_lookback)
    out = np.full(len(daily), Regime.UNDEFINED.value, dtype=object)
    up = (f > s) & (a > p.adx_trend)
    down = (f < s) & (a > p.adx_trend)
    rng = a < p.adx_range
    out[rng.to_numpy()] = Regime.RANGE.value
    out[up.to_numpy()] = Regime.TREND_UP.value
    out[down.to_numpy()] = Regime.TREND_DOWN.value
    out[(vol_pct > p.vol_extreme_pct).to_numpy()] = Regime.EXTREME_VOL.value
    warm = (s.isna() | a.isna()).to_numpy()
    out[warm] = Regime.UNDEFINED.value
    return pd.Series(out, index=daily.index, name="regime")


def allowed(regime: str, strategy: str) -> bool:
    return strategy in ALLOWED[Regime(regime)]
