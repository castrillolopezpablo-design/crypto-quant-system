"""Informe de investigación reproducible: python -m cqs.backtest.research --root <datos> --out <md>."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from cqs.backtest.costs import BITVAVO, KRAKEN
from cqs.backtest.metrics import compute_metrics, monte_carlo_drawdown, slippage_and_spread_cost
from cqs.backtest.validation import (
    _run,
    buy_and_hold,
    random_entry_baseline,
    sensitivity,
    walk_forward,
)
from cqs.core.timeframes import Timeframe
from cqs.data.store import ParquetStore
from cqs.risk import RiskLimits
from cqs.strategies import REGISTRY

GRIDS: dict[str, dict[str, list[Any]]] = {
    "trend": {"breakout_n": [10, 20, 40], "stop_atr": [2.5, 3.5], "trail_atr": [2.5, 3.5]},
    "breakout": {"squeeze_pct": [15.0, 25.0], "range_n": [15, 30], "trail_atr": [2.0, 3.0]},
    "mean_reversion": {"rsi_max": [30.0, 35.0], "z_max": [-2.0, -1.75], "adx_max": [20.0, 25.0]},
}

# Criterios para pasar a paper (definidos en el documento de la Fase 1, antes de ver resultados).
CRITERIA = {"min_trades": 30, "min_pf": 1.2, "min_sharpe": 0.7, "max_mc_dd_p95": 15.0}


def evaluate(root: str, exchange: str, symbols: list[str]) -> list[dict]:
    store = ParquetStore(root)
    limits = RiskLimits()
    rows = []
    for sym in symbols:
        h4 = store.load(exchange, sym, Timeframe.H4)
        d1 = store.load(exchange, sym, Timeframe.D1)
        if h4.empty:
            continue
        for name in REGISTRY:
            base = REGISTRY[name].default_params()
            full = _run(name, base, h4, d1, sym, BITVAVO)
            mf = compute_metrics(full)
            mk = compute_metrics(_run(name, base, h4, d1, sym, KRAKEN))
            wf = walk_forward(name, GRIDS[name], h4, d1, sym)
            oos_r = wf.oos_r()
            from cqs.backtest.engine import BacktestResult

            oos_res = BacktestResult(wf.oos_trades, full.equity, full.initial_equity)
            # Métricas OOS a partir de las operaciones encadenadas
            n_oos = len(oos_r)
            pnl = np.array([t.pnl for t in wf.oos_trades])
            pf_oos = (
                float(pnl[pnl > 0].sum() / -pnl[pnl < 0].sum())
                if (pnl < 0).any()
                else float("inf")
                if n_oos
                else 0.0
            )
            mc = monte_carlo_drawdown(oos_r, limits.risk_per_trade_pct[name])
            rnd = random_entry_baseline(h4, full.trades)
            sens = sensitivity(name, h4, d1, sym)
            sens_pos = (
                float((sens.loc[sens.factor != 1.0, "net_profit"] > 0).mean() * 100)
                if len(sens)
                else 0.0
            )
            start = h4.index[0] + pd.Timedelta(days=250)
            bh = buy_and_hold(h4, start, h4.index[-1])
            # Sharpe OOS aproximado: expectativa / desviación de R, anualizado por frecuencia
            years_oos = (
                max((wf.windows[-1]["test_end"] - wf.windows[0]["test_start"]).days / 365.25, 1e-9)
                if wf.windows
                else 1e-9
            )
            sr_oos = (
                float(oos_r.mean() / oos_r.std() * np.sqrt(n_oos / years_oos))
                if n_oos > 1 and oos_r.std() > 0
                else 0.0
            )
            passed = (
                n_oos >= CRITERIA["min_trades"]
                and pf_oos > CRITERIA["min_pf"]
                and sr_oos > CRITERIA["min_sharpe"]
                and mc["p95"] < CRITERIA["max_mc_dd_p95"]
            )
            rows.append(
                {
                    "exchange": exchange,
                    "symbol": sym,
                    "strategy": name,
                    "period": f"{start.date()} a {h4.index[-1].date()}",
                    "full": mf.as_dict(),
                    "full_spread_slippage_eur": round(
                        slippage_and_spread_cost(full, BITVAVO.spread_pct, BITVAVO.slippage_pct), 2
                    ),
                    "full_kraken_net_profit": round(mk.net_profit, 2),
                    "oos": {
                        "trades": n_oos,
                        "net_profit": round(float(pnl.sum()), 2) if n_oos else 0.0,
                        "expectancy_R": round(float(oos_r.mean()), 3) if n_oos else 0.0,
                        "profit_factor": round(pf_oos, 2),
                        "sharpe_trades": round(sr_oos, 2),
                        "compounded_return_pct": round(wf.oos_equity_return_pct, 2),
                    },
                    "walk_forward_windows": [
                        {k: (str(v) if isinstance(v, pd.Timestamp) else v) for k, v in w.items()}
                        for w in wf.windows
                    ],
                    "monte_carlo_dd": {k: round(v, 2) for k, v in mc.items()},
                    "random_baseline": {k: round(v, 3) for k, v in rnd.items()},
                    "sensitivity_positive_pct": round(sens_pos, 1),
                    "buy_and_hold_pct": round(bh, 1),
                    "passes_paper_criteria": bool(passed),
                }
            )
            del oos_res
    return rows


def to_markdown(rows: list[dict]) -> str:
    out = ["# Informe de validación (Fase 5)", ""]
    out.append(
        "Costes Bitvavo: 0,25 % taker por lado, spread 0,05 %, slippage 0,05 % por lado, "
        "latencia de una vela de 4h. Capital 500 €. Criterios para paper: "
        f"{CRITERIA}."
    )
    out.append("")
    out.append(
        "| Exchange | Par | Estrategia | Ops | Neto € | PF | E[R] | Sharpe | DD % | Ops OOS | "
        "Neto OOS € | PF OOS | E[R] OOS | DD MC p95 % | Azar pct | Sens. + % | Neto con Kraken € | Pasa |"
    )
    out.append("|" + " --- |" * 18)
    for r in rows:
        f, o = r["full"], r["oos"]
        out.append(
            f"| {r['exchange']} | {r['symbol']} | {r['strategy']} | {f['trades']} | "
            f"{f['net_profit']:.1f} | {f['profit_factor']:.2f} | {f['expectancy_R']:.2f} | "
            f"{f['sharpe']:.2f} | {f['max_drawdown_pct']:.1f} | {o['trades']} | {o['net_profit']:.1f} | "
            f"{o['profit_factor']:.2f} | {o['expectancy_R']:.2f} | {r['monte_carlo_dd']['p95']:.1f} | "
            f"{r['random_baseline']['percentile']:.0f} | {r['sensitivity_positive_pct']:.0f} | "
            f"{r['full_kraken_net_profit']:.1f} | {'sí' if r['passes_paper_criteria'] else 'no'} |"
        )
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--exchanges", default="bitvavo,binance")
    ap.add_argument("--symbols", default="BTC/EUR,ETH/EUR")
    ap.add_argument("--out", default="../research/validation")
    a = ap.parse_args()
    rows = []
    for ex in a.exchanges.split(","):
        rows += evaluate(a.root, ex, a.symbols.split(","))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(rows, indent=2, default=str, ensure_ascii=False))
    out.with_suffix(".md").write_text(to_markdown(rows), encoding="utf-8")
    print(to_markdown(rows))


if __name__ == "__main__":
    main()
