"""C. Volatility breakout.

Hipótesis: la volatilidad se agrupa y revierte a su media; tras una compresión (ancho de Bollinger
en percentil bajo), la ruptura del rango con volumen y ATR creciente inicia una expansión.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from cqs.indicators import atr, bollinger, prior_high, prior_low, rolling_percentile, sma
from cqs.strategies.base import Strategy, StrategyParams


@dataclass(frozen=True)
class BreakoutParams(StrategyParams):
    bb_n: int = 20
    squeeze_lookback: int = 120
    squeeze_pct: float = 20.0
    squeeze_recent: int = 6  # la compresión debe haberse dado en las últimas N velas
    range_n: int = 20
    vol_n: int = 20
    vol_mult: float = 1.5
    atr_n: int = 14
    atr_rising: int = 3
    max_stop_atr: float = 3.0
    trail_atr: float = 2.5
    fail_bars: int = 3


class VolatilityBreakout(Strategy):
    name = "breakout"

    @classmethod
    def default_params(cls) -> BreakoutParams:
        return BreakoutParams()

    def _raw(self, bars: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        assert isinstance(p, BreakoutParams)
        c = bars["close"]
        a = atr(bars, p.atr_n)
        width_pct = rolling_percentile(bollinger(c, p.bb_n)["width"], p.squeeze_lookback)
        squeezed = (width_pct < p.squeeze_pct).astype(float)
        recent_squeeze = squeezed.shift(1).rolling(p.squeeze_recent, min_periods=1).max() > 0
        level = prior_high(bars["high"], p.range_n)
        entry = (
            recent_squeeze
            & (c > level)
            & (bars["volume"] > p.vol_mult * sma(bars["volume"], p.vol_n))
            & (a > a.shift(p.atr_rising))
        )
        stop = np.maximum(prior_low(bars["low"], p.range_n), c - p.max_stop_atr * a)
        return pd.DataFrame(
            {
                "entry": entry,
                "stop": stop,
                "trail_atr": p.trail_atr,
                "atr": a,
                "entry_level": level,
                "fail_bars": float(p.fail_bars),
            },
            index=bars.index,
        )
