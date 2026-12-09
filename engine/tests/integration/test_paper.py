import numpy as np
import pandas as pd
import pytest
from sqlalchemy import func, select

from cqs.notify import LogNotifier
from cqs.paper.trader import PaperTrader, Quote, kill_switch, resume_halt
from cqs.persistence.store import StateStore, orders, trades
from cqs.risk import RiskLimits
from cqs.strategies.trend_filter import TrendFilterParams

P = TrendFilterParams(sma_n=20, band_pct=1.0, vol_n=10, target_vol_pct=1e6)  # peso 1


def series(closes, end="2026-03-01"):
    idx = pd.date_range(end=end, periods=len(closes), freq="1D", tz="UTC", name="ts")
    c = np.asarray(closes, float)
    o = np.concatenate([c[:1], c[:-1]])
    return pd.DataFrame(
        {
            "open": o,
            "high": np.maximum(o, c) * 1.002,
            "low": np.minimum(o, c) * 0.998,
            "close": c,
            "volume": 10.0,
        },
        index=idx,
    )


def up(n=60, start=100.0):
    return list(start * np.exp(np.linspace(0, 0.3, n)))


def q(px, spread=0.0002):
    return Quote(bid=px * (1 - spread / 2), ask=px * (1 + spread / 2))


def make(tmp_path, **lim):
    store = StateStore(f"sqlite:///{tmp_path}/s.db")
    limits = RiskLimits(**lim)
    return store, PaperTrader(store, limits, P, notifier=LogNotifier())


def count(store, table):
    with store.tx() as c:
        return c.execute(select(func.count()).select_from(table)).scalar_one()


def test_buys_in_uptrend_and_is_idempotent(tmp_path):
    store, tr = make(tmp_path)
    d = {"BTC/EUR": series(up()), "ETH/EUR": series(up(start=50))}
    now = pd.Timestamp("2026-03-02 00:10", tz="UTC")
    quotes = {s: q(float(df["close"].iloc[-1])) for s, df in d.items()}
    rep = tr.step(now, d, quotes)
    assert len(rep.actions) == 2, rep
    assert count(store, orders) == 2
    with store.tx() as c:
        pos = store.get_positions(c)
    notional = sum(p["qty"] * p["entry_price"] for p in pos.values())
    assert notional == pytest.approx(500 * 0.10, rel=0.01)  # 10 % del capital, sin superar
    # Reintento del mismo día / reinicio: nada nuevo
    tr2 = PaperTrader(store, RiskLimits(), P, notifier=LogNotifier())
    rep2 = tr2.step(now + pd.Timedelta(minutes=5), d, quotes)
    assert rep2.actions == [] and count(store, orders) == 2


def test_sells_when_trend_breaks_and_records_trade(tmp_path):
    store, tr = make(tmp_path)
    closes = up()
    d = {"BTC/EUR": series(closes)}
    tr.step(pd.Timestamp("2026-03-02 00:10", tz="UTC"), d, {"BTC/EUR": q(closes[-1])})
    crash = closes + [closes[-1] * 0.8]
    d2 = {"BTC/EUR": series(crash, end="2026-03-02")}
    rep = tr.step(pd.Timestamp("2026-03-03 00:10", tz="UTC"), d2, {"BTC/EUR": q(crash[-1])})
    assert any("venta" in a or "stop" in a for a in rep.actions)
    assert count(store, trades) == 1
    with store.tx() as c:
        t = c.execute(select(trades)).mappings().one()
    assert t["pnl"] < 0 and t["fees"] > 0


def test_stale_or_bad_data_blocks_trading(tmp_path):
    store, tr = make(tmp_path)
    d = {"BTC/EUR": series(up(), end="2026-02-25")}  # última vela de hace 5 días
    rep = tr.step(pd.Timestamp("2026-03-02 00:10", tz="UTC"), d, {"BTC/EUR": q(130)})
    assert rep.actions == [] and "desactualizados" in rep.skipped[0]
    assert any("no se opera" in m for m in tr.notify.sent)  # type: ignore[attr-defined]
    d = {"BTC/EUR": series(up())}
    rep = tr.step(pd.Timestamp("2026-03-02 00:10", tz="UTC"), d, {"BTC/EUR": q(130, spread=0.01)})
    assert rep.actions == [] and "spread" in rep.skipped[0]
    rep = tr.step(pd.Timestamp("2026-03-02 00:10", tz="UTC"), d, {"BTC/EUR": q(60)})
    assert rep.actions == [] and "incoherente" in rep.skipped[0]


def test_kill_switch_blocks_new_entries(tmp_path):
    store, tr = make(tmp_path)
    d = {"BTC/EUR": series(up())}
    with store.tx() as c:
        store.init_account(c, 500, "2026-03-02")
    with pytest.raises(PermissionError):
        kill_switch(store, True, who="")
    kill_switch(store, True, who="Pablo")
    rep = tr.step(pd.Timestamp("2026-03-02 00:10", tz="UTC"), d, {"BTC/EUR": q(up()[-1])})
    assert rep.halted and rep.actions == []
    kill_switch(store, False, who="Pablo")
    rep = tr.step(pd.Timestamp("2026-03-02 00:20", tz="UTC"), d, {"BTC/EUR": q(up()[-1])})
    # la decisión de esa vela ya quedó registrada como bloqueada: no se reintenta el mismo día
    assert count(store, orders) <= 1


def test_drawdown_halt_requires_human_resume(tmp_path):
    store, tr = make(tmp_path, trend_filter_allocation_pct=90.0, max_drawdown_pct=5.0)
    closes = up()
    d = {"BTC/EUR": series(closes)}
    tr.step(pd.Timestamp("2026-03-02 00:10", tz="UTC"), d, {"BTC/EUR": q(closes[-1])})
    # El precio cae un 10 % sin que el cierre diario lo refleje aún: la equity marca drawdown
    rep = tr.step(pd.Timestamp("2026-03-02 12:00", tz="UTC"), d, {"BTC/EUR": q(closes[-1] * 0.9)})
    assert rep.halted and rep.drawdown_pct >= 5
    with store.tx() as c:
        assert "max_drawdown" in store.get_account(c)["halts"]
    with pytest.raises(PermissionError):
        resume_halt(store, "max_drawdown", who=" ")
    resume_halt(store, "max_drawdown", who="Pablo")
    with store.tx() as c:
        assert "max_drawdown" not in store.get_account(c)["halts"]


def test_never_starts_live(tmp_path):
    store, tr = make(tmp_path)
    with store.tx() as c:
        store.init_account(c, 500, "2026-03-02")
        assert store.get_account(c)["mode"] == "paper"
        store.save_account(c, mode="live")
    with pytest.raises(RuntimeError):
        tr.step(
            pd.Timestamp("2026-03-02 00:10", tz="UTC"),
            {"BTC/EUR": series(up())},
            {"BTC/EUR": q(130)},
        )


def test_full_allocation_rejected_without_cash_for_fees(tmp_path):
    store, tr = make(tmp_path, trend_filter_allocation_pct=100.0)
    rep = tr.step(
        pd.Timestamp("2026-03-02 00:10", tz="UTC"),
        {"BTC/EUR": series(up())},
        {"BTC/EUR": q(up()[-1])},
    )
    assert rep.actions == [] and "efectivo insuficiente" in rep.skipped[0]
