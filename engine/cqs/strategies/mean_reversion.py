"""B. Mean reversion.

Hipótesis: en régimen lateral (ADX bajo), cierres por debajo de la banda inferior con RSI en
sobreventa revierten parcialmente hacia la media en pocas velas. Prohibida en tendencia fuerte.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from cqs.indicators import adx, atr, bollinger, rsi
from cqs.strategies.base import Strategy, StrategyParams


@dataclass(frozen=True)
class MeanReversionParams(StrategyParams):
    bb_n: int = 20
    bb_k: float = 2.0
    rsi_n: int = 14
    rsi_max: float = 30.0
    z_max: float = -2.0
    adx_max: float = 20.0
    atr_n: int = 14
    stop_atr: float = 1.5
    max_bars: int = 12


class MeanReversion(Strategy):
    name = "mean_reversion"

    @classmethod
    def default_params(cls) -> MeanReversionParams:
        return MeanReversionParams()

    def _raw(self, bars: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
        p = self.params
        assert isinstance(p, MeanReversionParams)
        c = bars["close"]
        bb = bollinger(c, p.bb_n, p.bb_k)
        a = atr(bars, p.atr_n)
        entry = (
            (c < bb["lower"])
            & (rsi(c, p.rsi_n) < p.rsi_max)
            & (bb["z"] < p.z_max)
            & (adx(bars, 14) < p.adx_max)
        )
        return pd.DataFrame(
            {
                "entry": entry,
                "stop": c - p.stop_atr * a,
                "exit": c >= bb["mid"],  # objetivo dinámico: vuelta a la media
                "max_bars": float(p.max_bars),
                "atr": a,
            },
            index=bars.index,
        )
