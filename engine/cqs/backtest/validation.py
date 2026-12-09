"""Validación de robustez: walk-forward, sensibilidad, Monte Carlo y comparativas."""

from __future__ import annotations

import itertools
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import pandas as pd

from cqs.backtest.costs import BITVAVO, CostModel
from cqs.backtest.engine import BacktestResult, Trade, run_backtest
from cqs.backtest.metrics import Metrics, compute_metrics
from cqs.strategies import REGISTRY
from cqs.strategies.base import StrategyParams

_SIGNAL_CACHE: dict[tuple[Any, ...], pd.DataFrame] = {}


def _run(
    name: str,
    params: StrategyParams,
    h4: pd.DataFrame,
    d1: pd.DataFrame,
    symbol: str,
    costs: CostModel,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> BacktestResult:
    key = (name, params, symbol, id(h4))
    sig = _SIGNAL_CACHE.get(key)
    if sig is None:  # señales causales sobre toda la serie, cacheadas por combinación
        sig = REGISTRY[name](params).signals(h4, d1)
        _SIGNAL_CACHE[key] = sig
    return run_backtest(h4, sig, name, symbol, costs=costs, start=start, end=end)


def score(m: Metrics, min_trades: int) -> float:
    """Criterio de selección en entrenamiento: expectativa neta en R, penalizando pocas operaciones.
    Nunca beneficio bruto."""
    if m.trades < min_trades:
        return -np.inf
    return m.expectancy_R * np.sqrt(m.trades)


@dataclass
class WalkForwardResult:
    windows: list[dict[str, Any]]
    oos_trades: list[Trade]
    oos_equity_return_pct: float

    def oos_r(self) -> np.ndarray:
        return np.array([t.r_multiple for t in self.oos_trades])


def walk_forward(
    name: str,
    grid: dict[str, list[Any]],
    h4: pd.DataFrame,
    d1: pd.DataFrame,
    symbol: str,
    costs: CostModel = BITVAVO,
    train_years: float = 2.0,
    test_months: int = 6,
    min_train_trades: int = 8,
    end: pd.Timestamp | None = None,
) -> WalkForwardResult:
    base = REGISTRY[name].default_params()
    combos = [dict(zip(grid, vals, strict=True)) for vals in itertools.product(*grid.values())]
    first = h4.index[0] + pd.Timedelta(days=250)  # calentamiento de la EMA 200 diaria
    last = end or h4.index[-1]
    t0 = first + pd.Timedelta(days=int(365 * train_years))
    windows, oos_trades = [], []
    growth = 1.0
    while t0 < last:
        t1 = min(t0 + pd.DateOffset(months=test_months), last)
        best, best_s, best_m = None, -np.inf, None
        for combo in combos:
            p = replace(base, **combo)
            m = compute_metrics(
                _run(
                    name,
                    p,
                    h4,
                    d1,
                    symbol,
                    costs,
                    t0 - pd.Timedelta(days=int(365 * train_years)),
                    t0,
                )
            )
            s = score(m, min_train_trades)
            if s > best_s:
                best, best_s, best_m = combo, s, m
        if best is None:
            windows.append(
                {
                    "test_start": t0,
                    "test_end": t1,
                    "params": None,
                    "note": "sin combinación con operaciones suficientes",
                }
            )
        else:
            res = _run(name, replace(base, **best), h4, d1, symbol, costs, t0, t1)
            m = compute_metrics(res)
            growth *= res.equity.iloc[-1] / res.initial_equity
            oos_trades += res.trades
            windows.append(
                {
                    "test_start": t0,
                    "test_end": t1,
                    "params": best,
                    "train_expectancy_R": best_m.expectancy_R if best_m else None,
                    "oos_trades": m.trades,
                    "oos_expectancy_R": m.expectancy_R,
                    "oos_net_profit": m.net_profit,
                }
            )
        t0 = t1
    return WalkForwardResult(windows, oos_trades, (growth - 1) * 100)


def sensitivity(
    name: str,
    h4: pd.DataFrame,
    d1: pd.DataFrame,
    symbol: str,
    costs: CostModel = BITVAVO,
    pct: float = 0.2,
    end: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Mueve cada parámetro numérico ±pct y mide el resultado neto."""
    base = REGISTRY[name].default_params()
    rows = []
    for field_name, val in base.as_dict().items():
        if isinstance(val, bool) or not isinstance(val, int | float):
            continue
        for f in (1 - pct, 1.0, 1 + pct):
            new = type(val)(round(val * f)) if isinstance(val, int) else val * f
            if isinstance(val, int) and new < 1:
                continue
            m = compute_metrics(
                _run(name, replace(base, **{field_name: new}), h4, d1, symbol, costs, end=end)
            )
            rows.append(
                {
                    "param": field_name,
                    "value": new,
                    "factor": f,
                    "trades": m.trades,
                    "net_profit": m.net_profit,
                    "expectancy_R": m.expectancy_R,
                    "pf": m.profit_factor,
                }
            )
    return pd.DataFrame(rows)


def buy_and_hold(
    h4: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp, costs: CostModel = BITVAVO
) -> float:
    seg = h4[(h4.index >= start) & (h4.index < end)]
    if seg.empty:
        return 0.0
    buy = costs.buy_price(seg["open"].iloc[0]) * (1 + costs.taker_fee_pct / 100)
    sell = costs.sell_price(seg["close"].iloc[-1]) * (1 - costs.taker_fee_pct / 100)
    return (sell / buy - 1) * 100


def random_entry_baseline(
    h4: pd.DataFrame,
    trades: list[Trade],
    costs: CostModel = BITVAVO,
    n: int = 2000,
    seed: int = 1,
) -> dict[str, float]:
    """Mismo número de operaciones y misma duración, entradas aleatorias: ¿la señal aporta algo?

    Devuelve el percentil de la expectativa (en % por operación) de la estrategia frente a la
    distribución aleatoria. > 95 sugiere ventaja; ~50 = indistinguible del azar.
    """
    if not trades:
        return {
            "percentile": float("nan"),
            "random_mean_pct": float("nan"),
            "strategy_pct": float("nan"),
        }
    rng = np.random.default_rng(seed)
    opens = h4["open"].to_numpy()
    durations = np.array([max(1, t.bars_held) for t in trades])
    strat = np.mean(
        [(t.exit_price / t.entry_price - 1) * 100 - costs.taker_fee_pct * 2 for t in trades]
    )
    rt = costs.roundtrip_pct
    means = np.empty(n)
    for k in range(n):
        starts = rng.integers(250, len(opens) - durations.max() - 2, size=len(durations))
        r = (opens[starts + durations] / opens[starts] - 1) * 100 - rt
        means[k] = r.mean()
    return {
        "percentile": float((means < strat).mean() * 100),
        "random_mean_pct": float(means.mean()),
        "strategy_pct": float(strat),
    }
