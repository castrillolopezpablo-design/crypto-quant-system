import numpy as np
import pandas as pd
import pytest

from cqs.core.timeframes import Timeframe
from cqs.data.resample import resample_ohlcv
from cqs.regime import ALLOWED, Regime, classify
from cqs.strategies import REGISTRY, SIGNAL_COLUMNS


@pytest.fixture(scope="module")
def market():
    # ~2 años de 15m con deriva alcista para que haya tendencias, rangos y entradas.
    rng = np.random.default_rng(5)
    n = 96 * 730
    idx = pd.date_range("2022-01-01", periods=n, freq="15min", tz="UTC", name="ts")
    drift = np.where((np.arange(n) // (96 * 120)) % 2 == 0, 0.00006, -0.00002)
    close = 30_000 * np.exp(np.cumsum(rng.normal(drift, 0.003)))
    open_ = np.concatenate([close[:1], close[:-1]])
    wick = np.abs(rng.normal(0, 0.0015, n)) * close
    df = pd.DataFrame(
        {
            "open": open_,
            "high": np.maximum(open_, close) + wick,
            "low": np.minimum(open_, close) - wick,
            "close": close,
            "volume": rng.lognormal(1, 0.5, n),
        },
        index=idx,
    )
    h4 = resample_ohlcv(df, Timeframe.M15, Timeframe.H4)
    d1 = resample_ohlcv(df, Timeframe.M15, Timeframe.D1)
    return h4, d1


@pytest.mark.parametrize("name", list(REGISTRY))
def test_signal_contract(market, name):
    h4, d1 = market
    sig = REGISTRY[name]().signals(h4, d1)
    assert list(sig.columns) == list(SIGNAL_COLUMNS)
    assert sig.index.equals(h4.index)
    entries = sig[sig["entry"]]
    assert (entries["stop"] < h4.loc[entries.index, "close"]).all()
    # Solo se entra en regímenes autorizados para la estrategia.
    assert entries["regime"].map(lambda r: name in ALLOWED[Regime(r)]).all()


@pytest.mark.parametrize("name", list(REGISTRY))
def test_signals_have_no_lookahead(market, name):
    h4, d1 = market
    strat = REGISTRY[name]()
    full = strat.signals(h4, d1)
    cut = h4.index[len(h4) * 3 // 4]
    part = strat.signals(
        h4[h4.index <= cut], d1[d1.index + pd.Timedelta(days=1) <= cut + pd.Timedelta(hours=4)]
    )
    pd.testing.assert_frame_equal(part, full.loc[part.index], check_dtype=False)


def test_some_strategies_trigger(market):
    h4, d1 = market
    counts = {n: int(REGISTRY[n]().signals(h4, d1)["entry"].sum()) for n in REGISTRY}
    assert sum(counts.values()) > 0, counts


def test_regime_blocks_downtrend_and_warmup(market):
    _, d1 = market
    reg = classify(d1)
    assert reg.iloc[:199].eq(Regime.UNDEFINED.value).all()
    assert not ALLOWED[Regime.TREND_DOWN]
    assert not ALLOWED[Regime.EXTREME_VOL]
    assert set(reg.unique()) <= {r.value for r in Regime}
