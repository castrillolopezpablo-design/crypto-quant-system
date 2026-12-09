import numpy as np
import pandas as pd
import pytest

from cqs.core.timeframes import Timeframe
from cqs.data.resample import resample_ohlcv
from cqs.indicators import (
    adx,
    atr,
    bollinger,
    ema,
    prior_high,
    rolling_percentile,
    rsi,
    sma,
)
from cqs.indicators.mtf import align_higher
from tests.conftest import make_ohlcv

INDICATORS = {
    "sma": lambda d: sma(d["close"], 20),
    "ema": lambda d: ema(d["close"], 50),
    "atr": lambda d: atr(d, 14),
    "adx": lambda d: adx(d, 14),
    "rsi": lambda d: rsi(d["close"], 14),
    "bb_lower": lambda d: bollinger(d["close"])["lower"],
    "bb_z": lambda d: bollinger(d["close"])["z"],
    "pct": lambda d: rolling_percentile(atr(d, 14), 100),
    "prior_high": lambda d: prior_high(d["high"], 20),
}


@pytest.mark.parametrize("name", list(INDICATORS))
def test_no_lookahead(name):
    """El valor en t no puede cambiar cuando se añaden velas posteriores a t."""
    df = make_ohlcv(800, seed=3)
    fn = INDICATORS[name]
    full = fn(df)
    for k in (250, 400, 799):
        part = fn(df.iloc[:k])
        pd.testing.assert_series_equal(part, full.iloc[:k], check_names=False)


def test_prior_high_excludes_current_bar():
    df = make_ohlcv(30)
    ph = prior_high(df["high"], 5)
    assert ph.iloc[10] == df["high"].iloc[5:10].max()


def test_rsi_extremes():
    up = pd.Series(np.arange(1.0, 60.0))
    assert rsi(up, 14).dropna().eq(100).all()
    down = pd.Series(np.arange(60.0, 1.0, -1))
    assert rsi(down, 14).dropna().lt(1).all()


def test_atr_constant_range():
    idx = pd.date_range("2024", periods=50, freq="1h", tz="UTC")
    df = pd.DataFrame(
        {"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.0, "volume": 1.0}, index=idx
    )
    assert atr(df, 14).dropna().round(10).eq(2.0).all()


def test_adx_high_in_clean_trend_low_in_noise():
    idx = pd.date_range("2024", periods=300, freq="1D", tz="UTC")
    c = pd.Series(np.linspace(100, 400, 300), index=idx)
    trend = pd.DataFrame(
        {"open": c.shift(1).fillna(100), "high": c + 1, "low": c - 1, "close": c, "volume": 1.0}
    )
    noise = make_ohlcv(300, Timeframe.D1, seed=11)
    assert adx(trend).iloc[-1] > 50
    assert adx(noise).iloc[-1] < adx(trend).iloc[-1]


def test_align_higher_uses_only_closed_daily_bars():
    m15 = make_ohlcv(96 * 5, start="2024-01-01")
    daily = resample_ohlcv(m15, Timeframe.M15, Timeframe.D1)
    h4 = resample_ohlcv(m15, Timeframe.M15, Timeframe.H4)
    al = align_higher(daily["close"], Timeframe.D1, pd.DatetimeIndex(h4.index), Timeframe.H4)
    # La vela 4h de 16:00 del 2 de enero cierra a las 20:00: solo ve el día 1 completo.
    t = pd.Timestamp("2024-01-02 16:00", tz="UTC")
    assert al.loc[t, "close"] == daily.loc[pd.Timestamp("2024-01-01", tz="UTC"), "close"]
    # La vela de 20:00 cierra a las 24:00, igual que el día 2: ya puede verlo.
    t2 = pd.Timestamp("2024-01-02 20:00", tz="UTC")
    assert al.loc[t2, "close"] == daily.loc[pd.Timestamp("2024-01-02", tz="UTC"), "close"]
    # Antes de que cierre el primer día no hay dato.
    assert pd.isna(al.iloc[0]["close"])
