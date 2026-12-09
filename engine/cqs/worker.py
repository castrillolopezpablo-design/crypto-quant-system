"""Worker 24/7: ejecuta el paso diario de paper de cada cartera tras el cierre UTC.

python -m cqs.worker            # bucle infinito
python -m cqs.worker --once     # un solo ciclo (útil para pruebas)

- Solo PAPER: PaperTrader rechaza cualquier otro modo.
- Idempotente: cada decisión tiene un id por día; reinicios o reintentos no duplican órdenes.
- Si un paso falla (exchange caído, datos malos) se notifica y se reintenta en el siguiente ciclo.
- Escribe un latido en CQS_HEARTBEAT para el healthcheck de Docker.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from cqs.core.timeframes import utc_now
from cqs.notify import Notifier, from_env

log = logging.getLogger("cqs.worker")
# CQS_ROOT permite fijar la raíz del repo cuando el paquete está instalado (Docker).
ROOT = Path(os.environ.get("CQS_ROOT") or Path(__file__).resolve().parents[2])
STEP_AFTER = pd.Timedelta(minutes=15)  # margen tras el cierre diario UTC
RETRY_EVERY = pd.Timedelta(minutes=10)


@dataclass(frozen=True)
class Portfolio:
    name: str
    db_url: str
    limits: Path
    symbols: tuple[str, ...]


def load_portfolios(path: Path, env: dict[str, str] | None = None) -> list[Portfolio]:
    env = dict(os.environ) if env is None else env
    out = []
    for p in yaml.safe_load(path.read_text()):
        url = env.get(p["db_env"])
        if not url:
            log.warning("cartera %s sin %s: se omite", p["name"], p["db_env"])
            continue
        lim = Path(p["limits"])
        out.append(
            Portfolio(
                name=p["name"],
                db_url=url,
                limits=lim if lim.is_absolute() else ROOT / lim,
                symbols=tuple(p["symbols"]),
            )
        )
    return out


class Scheduler:
    """Decide qué carteras toca ejecutar. Sin E/S, para poder probarlo."""

    def __init__(self) -> None:
        self.done: dict[str, str] = {}  # cartera -> día UTC completado
        self.last_try: dict[str, pd.Timestamp] = {}

    def due(self, name: str, now: pd.Timestamp) -> bool:
        day = now.normalize()
        if now < day + STEP_AFTER:
            return False
        if self.done.get(name) == str(day.date()):
            return False
        last = self.last_try.get(name)
        return last is None or now - last >= RETRY_EVERY

    def record(self, name: str, now: pd.Timestamp, ok: bool) -> None:
        self.last_try[name] = now
        if ok:
            self.done[name] = str(now.normalize().date())


def paper_step(p: Portfolio, now: pd.Timestamp, notifier: Notifier) -> None:
    from cqs.paper.cli import fetch_market
    from cqs.paper.trader import PaperTrader
    from cqs.persistence.store import StateStore
    from cqs.risk import RiskLimits

    trader = PaperTrader(StateStore(p.db_url), RiskLimits.from_yaml(p.limits), notifier=notifier)
    dailies, quotes = fetch_market("bitvavo", now, p.symbols)
    rep = trader.step(now, dailies, quotes)
    log.info("%s: %s", p.name, rep)


def cycle(
    portfolios: list[Portfolio],
    sched: Scheduler,
    now: pd.Timestamp,
    step: Callable[[Portfolio, pd.Timestamp], None],
    notifier: Notifier,
) -> list[str]:
    ran = []
    for p in portfolios:
        if not sched.due(p.name, now):
            continue
        try:
            step(p, now)
            sched.record(p.name, now, ok=True)
            ran.append(p.name)
        except Exception as exc:  # noqa: BLE001 - un fallo no debe tumbar el worker
            sched.record(p.name, now, ok=False)
            log.exception("paso fallido en %s", p.name)
            notifier.send(
                f"⚠️ Paso de paper fallido ({p.name}): {type(exc).__name__}. Se reintenta."
            )
    return ran


def heartbeat(path: str | None) -> None:
    if path:
        Path(path).write_text(utc_now().isoformat())


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    ap = argparse.ArgumentParser(prog="cqs-worker")
    ap.add_argument("--portfolios", default=str(ROOT / "config" / "portfolios.yaml"))
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=float, default=60.0)
    a = ap.parse_args(argv)
    portfolios = load_portfolios(Path(a.portfolios))
    if not portfolios:
        log.error("ninguna cartera configurada")
        return 1
    notifier = from_env()
    sched = Scheduler()
    hb = os.environ.get("CQS_HEARTBEAT")

    def step(p: Portfolio, now: pd.Timestamp) -> None:
        paper_step(p, now, notifier)

    log.info("worker arrancado (PAPER): %s", [p.name for p in portfolios])
    while True:
        cycle(portfolios, sched, utc_now(), step, notifier)
        heartbeat(hb)
        if a.once:
            return 0
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
