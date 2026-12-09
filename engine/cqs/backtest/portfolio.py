"""Backtest diario de cartera para el filtro de tendencia (varios activos, una posición por activo).

- Decisión al cierre del día t, ejecución en la apertura de t+1 con spread, slippage y comisión.
- El peso se fija al entrar; no hay rebalanceo mientras dura la posición.
- Órdenes por debajo del mínimo del exchange no se envían.
- El stop de catástrofe solo actúa si el mínimo del día lo toca (sistema caído), al precio del stop
  o a la apertura si hay hueco.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from cqs.backtest.costs import BITVAVO, CostModel
from cqs.strategies.trend_filter import TrendFilterParams, trend_filter_signals


@dataclass
class PortfolioResult:
    equity: pd.Series
    trades: pd.DataFrame
    exposure: pd.Series
    initial_equity: float


def run_trend_filter(
    dailies: dict[str, pd.DataFrame],
    params: TrendFilterParams,
    total_exposure: float = 0.4,
    initial_equity: float = 500.0,
    costs: CostModel = BITVAVO,
    use_catastrophe_stop: bool = False,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> PortfolioResult:
    if not 0 < total_exposure <= 1:
        raise ValueError("exposición total debe estar en (0, 1]: sin apalancamiento")
    syms = list(dailies)
    idx = dailies[syms[0]].index
    for s in syms[1:]:
        idx = idx.intersection(dailies[s].index)
    sig = {s: trend_filter_signals(dailies[s], params).reindex(idx) for s in syms}
    px = {s: dailies[s].reindex(idx) for s in syms}
    if start is not None:
        idx = idx[idx >= start]
    if end is not None:
        idx = idx[idx < end]
    OP = {s: px[s]["open"].reindex(idx).to_numpy(dtype=float) for s in syms}
    L = {s: px[s]["low"].reindex(idx).to_numpy(dtype=float) for s in syms}
    C = {s: px[s]["close"].reindex(idx).to_numpy(dtype=float) for s in syms}
    ST = {s: sig[s]["state"].reindex(idx).to_numpy(dtype=float) for s in syms}
    W = {s: sig[s]["weight"].reindex(idx).to_numpy(dtype=float) for s in syms}
    CS = {s: sig[s]["catastrophe_stop"].reindex(idx).to_numpy(dtype=float) for s in syms}
    per_asset = total_exposure / len(syms)
    cash = initial_equity
    qty = dict.fromkeys(syms, 0.0)
    entry = dict.fromkeys(syms, 0.0)
    entry_time: dict[str, pd.Timestamp | None] = dict.fromkeys(syms)
    stop = dict.fromkeys(syms, math.nan)
    fees_acc = dict.fromkeys(syms, 0.0)
    pending: dict[str, float | None] = dict.fromkeys(syms)  # +peso para comprar, 0 para vender
    trades, eq, expo = [], np.empty(len(idx)), np.empty(len(idx))

    def sell(s: str, t: pd.Timestamp, ref: float, reason: str) -> None:
        nonlocal cash
        p = costs.sell_price(ref)
        notional = qty[s] * p
        fee = costs.fee(notional)
        cash += notional - fee
        trades.append(
            {
                "symbol": s,
                "entry_time": entry_time[s],
                "exit_time": t,
                "entry": entry[s],
                "exit": p,
                "qty": qty[s],
                "fees": fees_acc[s] + fee,
                "pnl": qty[s] * (p - entry[s]) - fees_acc[s] - fee,
                "reason": reason,
            }
        )
        qty[s], stop[s], fees_acc[s] = 0.0, math.nan, 0.0

    for k, t in enumerate(idx):
        equity_open = cash + sum(qty[s] * OP[s][k] for s in syms)
        for s in syms:
            o = OP[s][k]
            if pending[s] is not None:
                w: float = pending[s] or 0.0
                pending[s] = None
                if w == 0 and qty[s] > 0:
                    sell(s, t, o, "señal")
                elif w > 0 and qty[s] == 0:
                    target = equity_open * w
                    p = costs.buy_price(o)
                    notional = min(target, cash / (1 + costs.taker_fee_pct / 100))
                    if notional >= costs.min_order_quote:
                        qty[s] = notional / p
                        fee = costs.fee(notional)
                        cash -= notional + fee
                        entry[s], entry_time[s], fees_acc[s] = p, t, fee
                        stop[s] = CS[s][k] if use_catastrophe_stop else math.nan
            if qty[s] > 0 and not math.isnan(stop[s]):
                if o <= stop[s]:
                    sell(s, t, o, "stop catástrofe (hueco)")
                elif L[s][k] <= stop[s]:
                    sell(s, t, stop[s], "stop catástrofe")
        # Decisiones al cierre
        for s in syms:
            st = ST[s][k]
            if k + 1 >= len(idx):
                continue
            if qty[s] > 0 and st == 0:
                pending[s] = 0.0
            elif qty[s] == 0 and st == 1:
                wk = W[s][k]
                if not np.isnan(wk):
                    pending[s] = float(wk) * per_asset
        held = sum(qty[s] * C[s][k] for s in syms)
        eq[k] = cash + held
        expo[k] = held / eq[k] if eq[k] > 0 else 0.0
    t_last = idx[-1]
    for s in syms:
        if qty[s] > 0:
            sell(s, t_last, C[s][-1], "fin del test")
    if len(idx):
        eq[-1] = cash
    return PortfolioResult(
        pd.Series(eq, index=idx), pd.DataFrame(trades), pd.Series(expo, index=idx), initial_equity
    )


def portfolio_stats(res: PortfolioResult) -> dict[str, float]:
    eq = res.equity
    r = eq.pct_change().dropna()
    yrs = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    sd = r.std()
    down = r[r < 0]
    dsd = math.sqrt((down**2).mean()) if len(down) else 0.0
    dd = float((1 - eq / eq.cummax()).max() * 100)
    tr = res.trades
    pnl = tr["pnl"] if len(tr) else pd.Series(dtype=float)
    return {
        "net_profit": float(eq.iloc[-1] - res.initial_equity),
        "net_return_pct": float((eq.iloc[-1] / res.initial_equity - 1) * 100),
        "cagr_pct": float(((eq.iloc[-1] / res.initial_equity) ** (1 / yrs) - 1) * 100),
        "sharpe": float(r.mean() / sd * math.sqrt(365)) if sd > 0 else 0.0,
        "sortino": float(r.mean() / dsd * math.sqrt(365)) if dsd > 0 else 0.0,
        "max_drawdown_pct": dd,
        "trades": int(len(tr)),
        "trades_per_year": float(len(tr) / yrs),
        "win_rate_pct": float((pnl > 0).mean() * 100) if len(pnl) else 0.0,
        "profit_factor": float(pnl[pnl > 0].sum() / -pnl[pnl < 0].sum())
        if (pnl < 0).any()
        else float("inf"),
        "avg_trade_eur": float(pnl.mean()) if len(pnl) else 0.0,
        "total_fees": float(tr["fees"].sum()) if len(tr) else 0.0,
        "avg_exposure_pct": float(res.exposure.mean() * 100),
        "years": yrs,
    }


def block_bootstrap_dd(
    daily_returns: np.ndarray, n: int = 5000, block: int = 30, seed: int = 0
) -> dict[str, float]:
    """Drawdown máximo de trayectorias remuestreadas por bloques (respeta rachas)."""
    rng = np.random.default_rng(seed)
    T = len(daily_returns)
    nb = math.ceil(T / block)
    dds, finals = np.empty(n), np.empty(n)
    for i in range(n):
        starts = rng.integers(0, T - block, size=nb)
        path = np.concatenate([daily_returns[s : s + block] for s in starts])[:T]
        g = np.cumprod(1 + path)
        dds[i] = (1 - g / np.maximum.accumulate(g)).max() * 100
        finals[i] = g[-1]
    return {
        "dd_p50": float(np.percentile(dds, 50)),
        "dd_p95": float(np.percentile(dds, 95)),
        "prob_loss_pct": float((finals < 1).mean() * 100),
    }
