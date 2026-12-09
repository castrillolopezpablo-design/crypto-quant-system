"""Contrato común de las estrategias.

Una estrategia NO decide tamaños ni envía órdenes: produce un DataFrame de señales sobre la
temporalidad de ejecución (4h). El motor de riesgo decide si se opera y con qué tamaño; el
backtester/ejecutor gestiona stops, trailing y salidas.

Columnas de salida:
  entry          bool   abrir largo al cierre de esta vela (se ejecuta en la apertura siguiente)
  stop           float  stop inicial (precio)
  take_profit    float  objetivo fijo o NaN
  exit           bool   señal de salida discrecional de la estrategia
  trail_atr      float  múltiplo de ATR para trailing stop (NaN = sin trailing)
  atr            float  ATR de la vela (para trailing y sizing)
  max_bars       float  salida por tiempo en nº de velas (NaN = sin límite)
  entry_level    float  nivel cuya pérdida invalida la entrada (NaN = no aplica)
  fail_bars      float  ventana en velas para invalidar la entrada (NaN = no aplica)
  regime         str    régimen diario vigente
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from typing import Any, ClassVar

import numpy as np
import pandas as pd

from cqs.core.timeframes import Timeframe
from cqs.indicators.mtf import align_higher
from cqs.regime import ALLOWED, Regime, RegimeParams, classify

SIGNAL_COLUMNS = (
    "entry",
    "stop",
    "take_profit",
    "exit",
    "trail_atr",
    "atr",
    "max_bars",
    "entry_level",
    "fail_bars",
    "regime",
)


@dataclass(frozen=True)
class StrategyParams:
    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


class Strategy(ABC):
    name: ClassVar[str]
    exec_tf: ClassVar[Timeframe] = Timeframe.H4

    def __init__(self, params: StrategyParams | None = None, regime: RegimeParams | None = None):
        self.params = params or self.default_params()
        self.regime_params = regime or RegimeParams()

    @classmethod
    @abstractmethod
    def default_params(cls) -> StrategyParams: ...

    @abstractmethod
    def _raw(self, bars: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
        """Señales sin filtrar por régimen. `daily` ya está alineado al índice de `bars`."""

    def signals(self, bars: pd.DataFrame, daily: pd.DataFrame) -> pd.DataFrame:
        daily_feat = daily.copy()
        daily_feat["regime"] = classify(daily, self.regime_params)
        aligned = align_higher(daily_feat, Timeframe.D1, pd.DatetimeIndex(bars.index), self.exec_tf)
        raw = self._raw(bars, aligned)
        regime = aligned["regime"].fillna(Regime.UNDEFINED.value)
        ok = regime.map(lambda r: self.name in ALLOWED[Regime(r)]).astype(bool)
        out = pd.DataFrame(index=bars.index)
        out["entry"] = (raw["entry"].fillna(False).astype(bool) & ok).to_numpy()
        out["stop"] = raw["stop"]
        for col, default in (
            ("take_profit", np.nan),
            ("trail_atr", np.nan),
            ("max_bars", np.nan),
            ("entry_level", np.nan),
            ("fail_bars", np.nan),
        ):
            out[col] = raw.get(col, default)
        out["exit"] = raw["exit"].fillna(False).astype(bool) if "exit" in raw else False
        out["atr"] = raw["atr"]
        out["regime"] = regime.to_numpy()
        # Una entrada sin stop válido por debajo del precio no se permite nunca.
        bad = out["entry"] & ~(out["stop"] < bars["close"])
        out.loc[bad, "entry"] = False
        return out[list(SIGNAL_COLUMNS)]
