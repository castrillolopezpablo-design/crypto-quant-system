"""D. Filtro de tendencia diario (asignación largo / liquidez).

Hipótesis: momentum de series temporales a horizonte de meses. Estar invertido solo cuando el
precio cotiza sobre su media de N días evita la mayor parte de las caídas largas (2018, 2022) con
pocas operaciones al año, de modo que las comisiones pesan poco.

Reglas (decisión al cierre diario, ejecución en la apertura siguiente):
- Entrada: cierre > SMA(N) × (1 + banda).
- Salida: cierre < SMA(N) × (1 − banda). La banda reduce entradas y salidas falsas.
- Tamaño: peso = min(peso_max_activo, vol_objetivo / vol_realizada_60d) × exposición_total / nº
  activos. Se fija al entrar y no se rebalancea (menos comisiones).
- Stop de catástrofe en el exchange: nivel de salida − 2 × ATR diario, por si el bot está caído.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from cqs.indicators import atr, sma


@dataclass(frozen=True)
class TrendFilterParams:
    sma_n: int = 100
    band_pct: float = 1.0
    vol_n: int = 60
    target_vol_pct: float = 40.0  # volatilidad anual objetivo por activo antes de escalar
    max_weight_per_asset: float = 1.0  # sobre la porción asignada al activo
    catastrophe_atr: float = 2.0

    def as_dict(self) -> dict[str, float | int]:
        return asdict(self)


def trend_filter_signals(daily: pd.DataFrame, p: TrendFilterParams) -> pd.DataFrame:
    """Estado deseado (1 invertido / 0 liquidez) al cierre de cada día y peso de volatilidad."""
    c = daily["close"]
    m = sma(c, p.sma_n)
    upper, lower = m * (1 + p.band_pct / 100), m * (1 - p.band_pct / 100)
    state = np.zeros(len(c))
    on = False
    cu, cl, cc = upper.to_numpy(), lower.to_numpy(), c.to_numpy()
    for i in range(len(c)):
        if np.isnan(cu[i]):
            on = False
        elif not on and cc[i] > cu[i]:
            on = True
        elif on and cc[i] < cl[i]:
            on = False
        state[i] = 1.0 if on else 0.0
    vol = np.log(c).diff().rolling(p.vol_n, min_periods=p.vol_n).std() * np.sqrt(365) * 100
    weight = (p.target_vol_pct / vol).clip(upper=p.max_weight_per_asset)
    return pd.DataFrame(
        {
            "state": state,
            "weight": weight,
            "sma": m,
            "exit_level": lower,
            "catastrophe_stop": lower - p.catastrophe_atr * atr(daily, 14),
        },
        index=daily.index,
    )
