"""Métricas de rendimiento. Siempre netas de comisiones, spread y slippage."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from cqs.backtest.engine import BacktestResult


@dataclass(frozen=True)
class Metrics:
    trades: int
    net_profit: float
    net_return_pct: float
    cagr_pct: float
    sharpe: float
    sortino: float
    max_drawdown_pct: float
    profit_factor: float
    win_rate_pct: float
    expectancy_eur: float
    expectancy_R: float
    avg_trade_pct: float
    total_costs: float
    exposure_pct: float
    years: float

    def as_dict(self) -> dict[str, float | int]:
        return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in asdict(self).items()}


def max_drawdown_pct(equity: pd.Series) -> float:
    if equity.empty:
        return 0.0
    peak = equity.cummax()
    return float(((equity / peak) - 1).min() * -100)


def compute_metrics(res: BacktestResult) -> Metrics:
    eq = res.equity
    tf = res.trades_frame()
    n = len(tf)
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9) if len(eq) > 1 else 1e-9
    final = float(eq.iloc[-1]) if len(eq) else res.initial_equity
    net = final - res.initial_equity
    daily = eq.resample("1D").last().dropna()
    rets = daily.pct_change().dropna()
    sd = rets.std()
    sharpe = float(rets.mean() / sd * math.sqrt(365)) if sd and sd > 0 else 0.0
    downside = rets[rets < 0]
    dd_sd = math.sqrt((downside**2).mean()) if len(downside) else 0.0
    sortino = float(rets.mean() / dd_sd * math.sqrt(365)) if dd_sd > 0 else 0.0
    if n:
        wins, losses = tf.loc[tf.pnl > 0, "pnl"].sum(), -tf.loc[tf.pnl < 0, "pnl"].sum()
        pf = float(wins / losses) if losses > 0 else float("inf")
        notional = tf["entry"] * tf["qty"]
        avg_trade = float((tf["pnl"] / notional).mean() * 100)
        held = (tf["exit_time"] - tf["entry_time"]).sum()
        exposure = float(held / (eq.index[-1] - eq.index[0]) * 100) if len(eq) > 1 else 0.0
        costs = float(tf["fees"].sum())
    else:
        pf, avg_trade, exposure, costs = 0.0, 0.0, 0.0, 0.0
    return Metrics(
        trades=n,
        net_profit=net,
        net_return_pct=net / res.initial_equity * 100,
        cagr_pct=((final / res.initial_equity) ** (1 / years) - 1) * 100 if final > 0 else -100.0,
        sharpe=sharpe,
        sortino=sortino,
        max_drawdown_pct=max_drawdown_pct(eq),
        profit_factor=pf,
        win_rate_pct=float((tf["pnl"] > 0).mean() * 100) if n else 0.0,
        expectancy_eur=float(tf["pnl"].mean()) if n else 0.0,
        expectancy_R=float(tf["R"].mean()) if n else 0.0,
        avg_trade_pct=avg_trade,
        total_costs=costs,
        exposure_pct=exposure,
        years=years,
    )


def slippage_and_spread_cost(res: BacktestResult, spread_pct: float, slippage_pct: float) -> float:
    """Coste implícito de spread + slippage (no aparece como comisión)."""
    tf = res.trades_frame()
    if tf.empty:
        return 0.0
    side = (spread_pct / 2 + slippage_pct) / 100
    return float((tf["qty"] * (tf["entry"] / (1 + side) + tf["exit"] / (1 - side)) * side).sum())


def monte_carlo_drawdown(
    r_multiples: np.ndarray, risk_pct: float, n: int = 10_000, seed: int = 0
) -> dict[str, float]:
    """Reordena las operaciones (bootstrap con reemplazo) y mide el drawdown en % del equity."""
    if len(r_multiples) == 0:
        return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "prob_loss_pct": 0.0}
    rng = np.random.default_rng(seed)
    samples = rng.choice(r_multiples, size=(n, len(r_multiples)), replace=True)
    growth = np.cumprod(1 + samples * risk_pct / 100, axis=1)
    growth = np.concatenate([np.ones((n, 1)), growth], axis=1)
    dd = (1 - growth / np.maximum.accumulate(growth, axis=1)).max(axis=1) * 100
    return {
        "p50": float(np.percentile(dd, 50)),
        "p95": float(np.percentile(dd, 95)),
        "p99": float(np.percentile(dd, 99)),
        "prob_loss_pct": float((growth[:, -1] < 1).mean() * 100),
    }
