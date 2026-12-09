"""A. Trend following.

Hipótesis: momentum de series temporales; en tendencia alcista diaria confirmada, las rupturas de
máximos de 4h tienden a continuar lo suficiente como para que el trailing capture colas positivas.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from cqs.indicators import adx, atr, ema, prior_high, sma
from cqs.strategies.base import Strategy, StrategyParams


@dataclass(frozen=True)
class TrendParams(StrategyParams):
    daily_fast: int = 50
    daily_slow: int = 200
    daily_adx_min: float = 20.0
    breakout_n: int = 20
    vol_n: int = 20
    exit_ema: int = 50
    atr_n: int = 14
    stop_atr: float = 3.0
    trail_atr: float = 3.0


class TrendFollowing(Strategy):
    name = "trend"

    @classmethod
    def default_params(cls) -> TrendParams:
        return TrendParams()

    def _raw(self, bars: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        assert isinstance(p, TrendParams)
        c = bars["close"]
        a = atr(bars, p.atr_n)
        trend_ok = (daily["_ema_fast"] > daily["_ema_slow"]) & (daily["_adx"] > p.daily_adx_min)
        entry = (
            trend_ok
            & (c > prior_high(bars["high"], p.breakout_n))
            & (bars["volume"] > sma(bars["volume"], p.vol_n))
        )
        return pd.DataFrame(
            {
                "entry": entry,
                "stop": c - p.stop_atr * a,
                "exit": c < ema(c, p.exit_ema),
                "trail_atr": p.trail_atr,
                "atr": a,
            },
            index=bars.index,
        )

    def signals(self, bars: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        assert isinstance(p, TrendParams)
        d = daily.copy()
        d["_ema_fast"] = ema(d["close"], p.daily_fast)
        d["_ema_slow"] = ema(d["close"], p.daily_slow)
        d["_adx"] = adx(d, 14)
        return super().signals(bars, d)
