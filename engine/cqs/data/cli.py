"""CLI de datos.

Ejemplos:
  python -m cqs.data.cli download --source ccxt:bitvavo --symbol BTC/EUR --tf 15m --since 2019-01-01
  python -m cqs.data.cli download --source binance-vision --symbol BTC/EUR --tf 15m --since 2020-01
  python -m cqs.data.cli build --exchange bitvavo --symbol BTC/EUR
  python -m cqs.data.cli report --exchange bitvavo --symbol BTC/EUR --cost 0.60
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import pandas as pd

from cqs.core.timeframes import Timeframe, utc_now
from cqs.data.fetch import binance_vision_monthly, fetch_ohlcv_history
from cqs.data.resample import resample_ohlcv
from cqs.data.stats import vol_stats
from cqs.data.store import ParquetStore
from cqs.data.validation import validate_ohlcv

log = logging.getLogger("cqs.data")


def _download(args: argparse.Namespace, store: ParquetStore) -> int:
    tf = Timeframe(args.tf)
    if args.source == "binance-vision":
        exchange = "binance"
        end = args.until or (utc_now() - pd.offsets.MonthBegin(1)).strftime("%Y-%m")
        df = binance_vision_monthly(args.symbol, tf, args.since[:7], end[:7])
    elif args.source.startswith("ccxt:"):
        import ccxt

        exchange = args.source.split(":", 1)[1]
        client = getattr(ccxt, exchange)({"enableRateLimit": True})
        since = store.last_timestamp(exchange, args.symbol, tf) or pd.Timestamp(
            args.since, tz="UTC"
        )
        df = fetch_ohlcv_history(client, args.symbol, tf, since, args.until, page_limit=args.limit)
    else:
        raise SystemExit(f"fuente desconocida: {args.source}")
    merged = store.upsert(exchange, args.symbol, tf, df)
    rep = validate_ohlcv(merged, tf)
    print(f"{exchange} {args.symbol}: +{len(df)} velas descargadas")
    print(rep.summary())
    return 0 if rep.ok else 2


def _build(args: argparse.Namespace, store: ParquetStore) -> int:
    base = store.load(args.exchange, args.symbol, Timeframe.M15)
    if base.empty:
        raise SystemExit("no hay velas de 15m; descarga primero")
    code = 0
    for tf in (Timeframe.H1, Timeframe.H4, Timeframe.D1):
        out = resample_ohlcv(base, Timeframe.M15, tf)
        store.replace(args.exchange, args.symbol, tf, out)
        rep = validate_ohlcv(out, tf)
        print(rep.summary())
        code = code or (0 if rep.ok else 2)
    return code


def _report(args: argparse.Namespace, store: ParquetStore) -> int:
    rows = []
    for tf in Timeframe:
        df = store.load(args.exchange, args.symbol, tf)
        if len(df) > 50:
            rows.append(vol_stats(df, tf, args.cost).as_dict())
    out = {"exchange": args.exchange, "symbol": args.symbol, "stats": rows}
    text = json.dumps(out, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    p = argparse.ArgumentParser(prog="cqs-data")
    p.add_argument("--root", default="data", help="carpeta raíz de Parquet")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("download")
    d.add_argument("--source", required=True, help="ccxt:<exchange> | binance-vision")
    d.add_argument("--symbol", required=True)
    d.add_argument("--tf", default="15m", choices=[t.value for t in Timeframe])
    d.add_argument("--since", default="2019-01-01")
    d.add_argument("--until", default=None)
    d.add_argument("--limit", type=int, default=1000)

    b = sub.add_parser("build")
    b.add_argument("--exchange", required=True)
    b.add_argument("--symbol", required=True)

    r = sub.add_parser("report")
    r.add_argument("--exchange", required=True)
    r.add_argument("--symbol", required=True)
    r.add_argument("--cost", type=float, default=0.60, help="coste ida y vuelta en %%")
    r.add_argument("--out", default=None)

    args = p.parse_args(argv)
    store = ParquetStore(args.root)
    handlers = {"download": _download, "build": _build, "report": _report}
    return handlers[args.cmd](args, store)


if __name__ == "__main__":
    sys.exit(main())
