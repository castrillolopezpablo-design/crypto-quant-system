import numpy as np
import pandas as pd
import pytest

from cqs.backtest.costs import CostModel
from cqs.backtest.engine import run_backtest
from cqs.backtest.metrics import compute_metrics, max_drawdown_pct, monte_carlo_drawdown
from cqs.strategies import SIGNAL_COLUMNS

FREE = CostModel(0, 0, 0, 0)


def bars(prices_ohlc):
    idx = pd.date_range("2024-01-01", periods=len(prices_ohlc), freq="4h", tz="UTC", name="ts")
    df = pd.DataFrame(prices_ohlc, columns=["open", "high", "low", "close"], index=idx)
    df["volume"] = 1e6
    return df


def signals(df, entry_at=(), stop=90.0, **cols):
    s = pd.DataFrame(index=df.index)
    s["entry"] = False
    s.loc[df.index[list(entry_at)], "entry"] = True
    s["stop"] = stop
    s["take_profit"] = cols.get("take_profit", np.nan)
    s["exit"] = False
    s["trail_atr"] = np.nan
    s["atr"] = 1.0
    s["max_bars"] = cols.get("max_bars", np.nan)
    s["entry_level"] = np.nan
    s["fail_bars"] = np.nan
    s["regime"] = "trend_up"
    return s[list(SIGNAL_COLUMNS)]


def test_entry_next_open_and_stop_hit():
    df = bars([[100, 101, 99, 100], [102, 103, 101, 102], [101, 101, 85, 88], [88, 89, 87, 88]])
    res = run_backtest(df, signals(df, [0]), "trend", "BTC/EUR", costs=FREE)
    t = res.trades[0]
    assert t.entry_time == df.index[1] and t.entry_price == 102  # latencia: apertura siguiente
    assert t.exit_price == 90 and t.exit_reason == "stop"
    assert t.r_multiple == pytest.approx(-1.0)


def test_gap_below_stop_exits_at_open():
    df = bars([[100, 101, 99, 100], [100, 101, 99, 100], [80, 82, 79, 81]])
    t = run_backtest(df, signals(df, [0]), "trend", "BTC/EUR", costs=FREE).trades[0]
    assert t.exit_price == 80 and "hueco" in t.exit_reason


def test_stop_assumed_before_target_in_same_bar():
    df = bars([[100, 101, 99, 100], [100, 101, 99, 100], [100, 130, 85, 100]])
    t = run_backtest(df, signals(df, [0], take_profit=120), "trend", "BTC/EUR", costs=FREE).trades[
        0
    ]
    assert t.exit_reason == "stop"


def test_fees_and_slippage_reduce_pnl_exactly():
    df = bars(
        [[100, 101, 99, 100], [100, 101, 99, 100], [110, 111, 109, 110], [110, 110, 110, 110]]
    )
    cm = CostModel(taker_fee_pct=0.25, spread_pct=0.0, slippage_pct=0.0)
    res = run_backtest(df, signals(df, [0], max_bars=1), "trend", "BTC/EUR", costs=cm)
    t = res.trades[0]
    gross = t.qty * (110 - 100)
    assert t.pnl == pytest.approx(gross - t.qty * (100 + 110) * 0.0025)
    assert res.equity.iloc[-1] == pytest.approx(500 + t.pnl)


def test_risk_engine_sizes_position():
    df = bars([[100, 101, 99, 100], [100, 101, 99, 100], [100, 101, 99, 100]])
    t = run_backtest(df, signals(df, [0]), "trend", "BTC/EUR", costs=FREE).trades[0]
    assert t.risk_eur == pytest.approx(2.5, rel=1e-6)  # 0,5 % de 500 €


def test_metrics_and_drawdown():
    eq = pd.Series([100, 120, 90, 130], index=pd.date_range("2024", periods=4, freq="1D", tz="UTC"))
    assert max_drawdown_pct(eq) == pytest.approx(25.0)
    df = bars([[100, 101, 99, 100]] * 5)
    m = compute_metrics(run_backtest(df, signals(df), "trend", "BTC/EUR"))
    assert m.trades == 0 and m.net_profit == 0


def test_monte_carlo_bounds():
    mc = monte_carlo_drawdown(np.array([1.0, -1.0, 2.0, -1.0]), risk_pct=0.5, n=500)
    assert 0 <= mc["p50"] <= mc["p95"] <= mc["p99"] < 5
