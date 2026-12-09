"""CLI de paper trading.

python -m cqs.paper.cli --db sqlite:///paper/state.db step
python -m cqs.paper.cli --db sqlite:///paper/doge.db --limits config/risk_limits_doge.yaml \
    step --symbols DOGE/EUR
python -m cqs.paper.cli --db sqlite:///paper/state.db status
python -m cqs.paper.cli --db sqlite:///paper/state.db kill --who Pablo
python -m cqs.paper.cli --db sqlite:///paper/state.db resume --reason max_drawdown --who Pablo
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import select

from cqs.core.ohlcv import from_ccxt_rows
from cqs.core.timeframes import Timeframe, last_closed_open_time, utc_now
from cqs.data.fetch import with_retries
from cqs.notify import from_env
from cqs.paper.trader import PaperTrader, Quote, kill_switch, resume_halt
from cqs.persistence.store import StateStore, equity_snapshots, trades
from cqs.risk import RiskLimits

SYMBOLS = ("BTC/EUR", "ETH/EUR")
ROOT = Path(os.environ.get("CQS_ROOT") or Path(__file__).resolve().parents[3])


def fetch_market(
    exchange: str, now: pd.Timestamp, symbols: tuple[str, ...] = SYMBOLS
) -> tuple[dict[str, pd.DataFrame], dict[str, Quote]]:
    import ccxt

    client = getattr(ccxt, exchange)({"enableRateLimit": True})
    dailies, quotes = {}, {}
    last_closed = last_closed_open_time(now, Timeframe.D1)
    for s in symbols:
        sym = s
        rows = with_retries(lambda: client.fetch_ohlcv(sym, "1d", limit=400))  # noqa: B023
        df = from_ccxt_rows(rows)
        dailies[s] = df[df.index <= last_closed]
        t = with_retries(lambda: client.fetch_ticker(sym))  # noqa: B023
        quotes[s] = Quote(bid=float(t["bid"]), ask=float(t["ask"]))
    return dailies, quotes


def status(store: StateStore) -> dict:
    with store.tx() as conn:
        acct = store.get_account(conn)
        pos = store.get_positions(conn)
        tr = [dict(r) for r in conn.execute(select(trades)).mappings()]
        last = (
            conn.execute(select(equity_snapshots).order_by(equity_snapshots.c.at.desc()))
            .mappings()
            .first()
        )
    return {
        "mode": acct["mode"],
        "cash": round(acct["cash"], 2),
        "peak_equity": round(acct["peak_equity"], 2),
        "halts": sorted(acct["halts"]),
        "positions": {
            k: {"qty": v["qty"], "entry": v["entry_price"], "stop": v["stop_price"]}
            for k, v in pos.items()
        },
        "closed_trades": len(tr),
        "net_pnl_closed": round(sum(t["pnl"] for t in tr), 2),
        "last_snapshot": {k: (str(v) if k == "at" else round(v, 4)) for k, v in dict(last).items()}
        if last
        else None,
    }


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(prog="cqs-paper")
    ap.add_argument("--db", default="sqlite:///paper/state.db")
    ap.add_argument("--limits", default=str(ROOT / "config" / "risk_limits.yaml"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    st = sub.add_parser("step")
    st.add_argument("--exchange", default="bitvavo")
    st.add_argument("--equity", type=float, default=500.0)
    st.add_argument(
        "--symbols", default=",".join(SYMBOLS), help="pares separados por comas (p. ej. DOGE/EUR)"
    )
    sub.add_parser("status")
    k = sub.add_parser("kill")
    k.add_argument("--who", required=True)
    k.add_argument("--off", action="store_true")
    r = sub.add_parser("resume")
    r.add_argument("--reason", required=True)
    r.add_argument("--who", required=True)
    a = ap.parse_args(argv)
    if a.db.startswith("sqlite:///"):
        Path(a.db.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    store = StateStore(a.db)
    if a.cmd == "step":
        now = utc_now()
        trader = PaperTrader(
            store, RiskLimits.from_yaml(a.limits), notifier=from_env(), initial_equity=a.equity
        )
        symbols = tuple(x.strip() for x in a.symbols.split(",") if x.strip())
        dailies, quotes = fetch_market(a.exchange, now, symbols)
        rep = trader.step(now, dailies, quotes)
        print(json.dumps(rep.__dict__, default=str, ensure_ascii=False, indent=1))
    elif a.cmd == "status":
        print(json.dumps(status(store), default=str, ensure_ascii=False, indent=1))
    elif a.cmd == "kill":
        kill_switch(store, on=not a.off, who=a.who)
    elif a.cmd == "resume":
        resume_halt(store, a.reason, a.who)
    return 0


if __name__ == "__main__":
    sys.exit(main())
