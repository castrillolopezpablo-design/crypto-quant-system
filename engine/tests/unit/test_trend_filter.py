import numpy as np
import pandas as pd
import pytest

from cqs.backtest.costs import CostModel
from cqs.backtest.portfolio import block_bootstrap_dd, portfolio_stats, run_trend_filter
from cqs.core.timeframes import Timeframe
from cqs.strategies.trend_filter import TrendFilterParams, trend_filter_signals
from tests.conftest import make_ohlcv

FREE = CostModel(0, 0, 0, 0, min_order_quote=0)


def daily(closes):
    idx = pd.date_range("2024-01-01", periods=len(closes), freq="1D", tz="UTC", name="ts")
    c = np.asarray(closes, dtype=float)
    o = np.concatenate([c[:1], c[:-1]])
    return pd.DataFrame(
        {
            "open": o,
            "high": np.maximum(o, c) * 1.001,
            "low": np.minimum(o, c) * 0.999,
            "close": c,
            "volume": 1.0,
        },
        index=idx,
    )


P = TrendFilterParams(sma_n=5, band_pct=2.0, vol_n=5, target_vol_pct=1e6)


def test_hysteresis_band():
    # Sube (entra), cae poco dentro de la banda (sigue), cae fuerte (sale)
    closes = [100] * 6 + [110, 112, 114, 116, 113.5, 112, 95, 90]
    s = trend_filter_signals(daily(closes), P)["state"].to_numpy()
    assert s[6] == 1 and s[10] == 1
    assert s[-1] == 0


def test_signals_no_lookahead():
    d = make_ohlcv(600, Timeframe.D1, seed=9)
    p = TrendFilterParams()
    full = trend_filter_signals(d, p)
    part = trend_filter_signals(d.iloc[:400], p)
    pd.testing.assert_frame_equal(part, full.iloc[:400])


def test_entry_next_open_and_exposure_cap():
    closes = [100] * 6 + list(np.linspace(105, 150, 20))
    d = {"BTC/EUR": daily(closes)}
    res = run_trend_filter(d, P, total_exposure=0.4, costs=FREE)
    tr = res.trades.iloc[0]
    sig_day = res.equity.index[6]
    assert tr["entry_time"] == sig_day + pd.Timedelta(days=1)
    assert tr["entry"] == d["BTC/EUR"].loc[sig_day + pd.Timedelta(days=1), "open"]
    assert res.exposure.max() <= 0.4 * (150 / 105) + 1e-9  # solo crece por revalorización


def test_fees_accounted():
    closes = [100] * 6 + [110] * 5 + [80] * 5
    cm = CostModel(taker_fee_pct=0.25, spread_pct=0, slippage_pct=0, min_order_quote=0)
    res = run_trend_filter({"X": daily(closes)}, P, total_exposure=1.0, costs=cm)
    tr = res.trades.iloc[0]
    expected = (
        tr["qty"] * (tr["exit"] - tr["entry"]) - tr["qty"] * (tr["entry"] + tr["exit"]) * 0.0025
    )
    assert tr["pnl"] == pytest.approx(expected)
    assert res.equity.iloc[-1] == pytest.approx(500 + tr["pnl"])


def test_no_leverage_allowed():
    with pytest.raises(ValueError):
        run_trend_filter({"X": daily([100] * 10)}, P, total_exposure=1.5)


def test_flat_market_stays_in_cash():
    res = run_trend_filter({"X": daily([100] * 50)}, P, total_exposure=1.0)
    assert res.trades.empty and res.equity.iloc[-1] == 500
    assert portfolio_stats(res)["trades"] == 0


def test_block_bootstrap_bounds():
    r = np.random.default_rng(0).normal(0.0005, 0.02, 1000)
    mc = block_bootstrap_dd(r, n=200)
    assert 0 < mc["dd_p50"] <= mc["dd_p95"] < 100
