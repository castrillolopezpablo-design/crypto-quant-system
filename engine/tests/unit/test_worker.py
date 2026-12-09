from pathlib import Path

import pandas as pd

from cqs.notify import LogNotifier
from cqs.worker import Portfolio, Scheduler, cycle, load_portfolios

CFG = Path(__file__).resolve().parents[3] / "config" / "portfolios.yaml"
T = pd.Timestamp


def ports():
    return [
        Portfolio("principal", "sqlite://", Path("x"), ("BTC/EUR",)),
        Portfolio("doge", "sqlite://", Path("y"), ("DOGE/EUR",)),
    ]


class Spy(LogNotifier):
    def __init__(self):
        self.msgs = []

    def send(self, text):
        self.msgs.append(text)


def test_not_before_0015_then_once_per_day():
    s, calls = Scheduler(), []
    step = lambda p, now: calls.append((p.name, now))  # noqa: E731
    n = Spy()
    assert cycle(ports(), s, T("2026-12-10 00:10", tz="UTC"), step, n) == []
    assert cycle(ports(), s, T("2026-12-10 00:15", tz="UTC"), step, n) == ["principal", "doge"]
    assert cycle(ports(), s, T("2026-12-10 12:00", tz="UTC"), step, n) == []
    assert cycle(ports(), s, T("2026-12-11 00:16", tz="UTC"), step, n) == ["principal", "doge"]


def test_failure_is_isolated_notified_and_retried():
    s, n = Scheduler(), Spy()
    fail = {"doge": 1}

    def step(p, now):
        if fail.get(p.name):
            fail[p.name] -= 1
            raise ConnectionError("bitvavo caído")

    assert cycle(ports(), s, T("2026-12-10 00:15", tz="UTC"), step, n) == ["principal"]
    assert len(n.msgs) == 1 and "doge" in n.msgs[0]
    # antes de 10 min no reintenta; después sí
    assert cycle(ports(), s, T("2026-12-10 00:20", tz="UTC"), step, n) == []
    assert cycle(ports(), s, T("2026-12-10 00:26", tz="UTC"), step, n) == ["doge"]


def test_load_portfolios_skips_missing_db():
    ps = load_portfolios(CFG, env={"CQS_DB_URL": "sqlite:///a.db"})
    assert [p.name for p in ps] == ["principal"]
    assert ps[0].symbols == ("BTC/EUR", "ETH/EUR") and ps[0].limits.exists()
    both = load_portfolios(CFG, env={"CQS_DB_URL": "a", "CQS_DOGE_DB_URL": "b"})
    assert [p.name for p in both] == ["principal", "doge"]
