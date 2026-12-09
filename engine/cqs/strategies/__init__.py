"""Registro de estrategias. Cada una se activa/desactiva de forma independiente."""

from cqs.strategies.base import SIGNAL_COLUMNS, Strategy
from cqs.strategies.breakout import BreakoutParams, VolatilityBreakout
from cqs.strategies.mean_reversion import MeanReversion, MeanReversionParams
from cqs.strategies.trend import TrendFollowing, TrendParams

REGISTRY: dict[str, type[Strategy]] = {
    TrendFollowing.name: TrendFollowing,
    MeanReversion.name: MeanReversion,
    VolatilityBreakout.name: VolatilityBreakout,
}

__all__ = [
    "REGISTRY",
    "SIGNAL_COLUMNS",
    "BreakoutParams",
    "MeanReversion",
    "MeanReversionParams",
    "Strategy",
    "TrendFollowing",
    "TrendParams",
    "VolatilityBreakout",
]
