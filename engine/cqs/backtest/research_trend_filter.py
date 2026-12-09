"""Validación del filtro de tendencia diario.

python -m cqs.backtest.research_trend_filter --root <datos> --out ../research/trend_filter
"""

from __future__ import annotations

import argparse
import itertools
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from cqs.backtest.costs import BITVAVO, KRAKEN
from cqs.backtest.portfolio import block_bootstrap_dd, portfolio_stats, run_trend_filter
from cqs.core.timeframes import Timeframe
from cqs.data.store import ParquetStore
from cqs.strategies.trend_filter import TrendFilterParams

GRID: dict[str, list[Any]] = {"sma_n": [50, 100, 150, 200], "band_pct": [0.0, 1.0, 2.0]}
WARMUP = pd.Timedelta(days=260)


def buy_and_hold(
    dailies: dict[str, pd.DataFrame], exposure: float, start: pd.Timestamp
) -> dict[str, float]:
    syms = list(dailies)
    idx = dailies[syms[0]].index
    for s in syms[1:]:
        idx = idx.intersection(dailies[s].index)
    idx = idx[idx >= start]
    per = exposure / len(syms)
    eq = pd.Series(1 - exposure, index=idx)
    side = (BITVAVO.spread_pct / 2 + BITVAVO.slippage_pct + BITVAVO.taker_fee_pct) / 100
    for s in syms:
        c = dailies[s]["close"].reindex(idx)
        eq = eq + per * (1 - side) * c / dailies[s]["open"].reindex(idx).iloc[0]
    r = eq.pct_change().dropna()
    yrs = (idx[-1] - idx[0]).days / 365.25
    return {
        "cagr_pct": float((eq.iloc[-1] ** (1 / yrs) - 1) * 100),
        "sharpe": float(r.mean() / r.std() * np.sqrt(365)),
        "max_drawdown_pct": float((1 - eq / eq.cummax()).max() * 100),
        "net_return_pct": float((eq.iloc[-1] - 1) * 100),
    }


def walk_forward(dailies, exposure: float, start, train_years=2.0, test_months=6):
    combos = [dict(zip(GRID, v, strict=True)) for v in itertools.product(*GRID.values())]
    last = min(d.index[-1] for d in dailies.values())
    t0 = start + pd.Timedelta(days=int(365 * train_years))
    eq_parts, windows, trades = [], [], []
    level = 500.0
    while t0 < last:
        t1 = min(t0 + pd.DateOffset(months=test_months), last)
        best: dict[str, Any] = {}
        best_s = -np.inf
        for c in combos:
            res = run_trend_filter(
                dailies,
                TrendFilterParams(**c),
                exposure,
                start=t0 - pd.Timedelta(days=int(365 * train_years)),
                end=t0,
            )
            s = portfolio_stats(res)["sharpe"]
            if s > best_s:
                best, best_s = c, s
        res = run_trend_filter(
            dailies,
            TrendFilterParams(**best),
            exposure,
            initial_equity=level,
            start=t0,
            end=t1 + pd.Timedelta(days=1),
        )
        eq_parts.append(res.equity)
        if len(res.trades):
            trades.append(res.trades)
        level = float(res.equity.iloc[-1])
        windows.append(
            {
                "test_start": str(t0.date()),
                "test_end": str(t1.date()),
                "params": best,
                "train_sharpe": round(best_s, 2),
                "test_return_pct": round((res.equity.iloc[-1] / res.equity.iloc[0] - 1) * 100, 2),
            }
        )
        t0 = t1 + pd.Timedelta(days=1)
    eq = pd.concat(eq_parts)
    eq = eq[~eq.index.duplicated(keep="last")]
    from cqs.backtest.portfolio import PortfolioResult

    tr = pd.concat(trades) if trades else pd.DataFrame(columns=["pnl", "fees"])
    return windows, PortfolioResult(eq, tr, pd.Series(0.0, index=eq.index), 500.0)


def evaluate(root: str, exchange: str) -> dict:
    store = ParquetStore(root)
    dailies = {s: store.load(exchange, s, Timeframe.D1) for s in ("BTC/EUR", "ETH/EUR")}
    common = dailies["BTC/EUR"].index.intersection(dailies["ETH/EUR"].index)
    start = common[0] + WARMUP
    base = TrendFilterParams()
    out: dict = {"exchange": exchange, "period": f"{start.date()} a {common[-1].date()}"}

    # 1) Parámetros fijados a priori, exposición total 100 % (sin apalancamiento) como referencia
    full = run_trend_filter(dailies, base, 1.0, start=start)
    out["fixed_100"] = portfolio_stats(full)
    out["fixed_100_kraken"] = portfolio_stats(
        run_trend_filter(dailies, base, 1.0, costs=KRAKEN, start=start)
    )
    out["buy_hold_100"] = buy_and_hold(dailies, 1.0, start)

    # 2) Sensibilidad: todas las combinaciones de la rejilla
    sens = []
    for c in itertools.product(*GRID.values()):
        p = replace(base, **dict(zip(GRID, c, strict=True)))
        st = portfolio_stats(run_trend_filter(dailies, p, 1.0, start=start))
        sens.append(
            {
                **dict(zip(GRID, c, strict=True)),
                "sharpe": round(st["sharpe"], 2),
                "cagr_pct": round(st["cagr_pct"], 1),
                "max_dd_pct": round(st["max_drawdown_pct"], 1),
            }
        )
    out["sensitivity"] = sens
    bh_sharpe = out["buy_hold_100"]["sharpe"]
    out["sensitivity_beats_bh_sharpe_pct"] = float(
        np.mean([s["sharpe"] > bh_sharpe for s in sens]) * 100
    )

    # 3) Walk-forward fuera de muestra
    windows, wf = walk_forward(dailies, 1.0, start)
    out["walk_forward_windows"] = windows
    out["walk_forward_oos"] = portfolio_stats(wf)
    out["buy_hold_oos_period"] = buy_and_hold(dailies, 1.0, wf.equity.index[0])
    oos_r = wf.equity.pct_change().dropna().to_numpy()
    out["walk_forward_mc"] = block_bootstrap_dd(oos_r)

    # 4) Exposición compatible con cada límite de drawdown (la DD escala ~linealmente)
    rows = []
    for e in (0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 0.8, 1.0):
        res = run_trend_filter(dailies, base, e, start=start)
        st = portfolio_stats(res)
        mc = block_bootstrap_dd(res.equity.pct_change().dropna().to_numpy(), n=2000)
        rows.append(
            {
                "exposure_pct": int(e * 100),
                "cagr_pct": round(st["cagr_pct"], 2),
                "eur_per_year_on_500": round(500 * st["cagr_pct"] / 100, 1),
                "max_dd_pct": round(st["max_drawdown_pct"], 1),
                "mc_dd_p95": round(mc["dd_p95"], 1),
                "trades_per_year": round(st["trades_per_year"], 1),
                "fees_eur": round(st["total_fees"], 2),
            }
        )
    out["exposure_table"] = rows
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--exchanges", default="binance,bitvavo")
    ap.add_argument("--out", default="../research/trend_filter")
    a = ap.parse_args()
    res = [evaluate(a.root, ex) for ex in a.exchanges.split(",")]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(res, indent=2, default=str, ensure_ascii=False))
    print(json.dumps(res, indent=1, default=str, ensure_ascii=False)[:20000])


if __name__ == "__main__":
    main()
