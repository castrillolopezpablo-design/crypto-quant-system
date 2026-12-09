import pytest

from cqs.core.timeframes import Timeframe
from cqs.data.resample import resample_ohlcv
from tests.conftest import make_ohlcv


def test_resample_values():
    df = make_ohlcv(16 * 3)  # exactamente 3 velas de 4h
    out = resample_ohlcv(df, Timeframe.M15, Timeframe.H4)
    assert len(out) == 3
    first = df.iloc[:16]
    row = out.iloc[0]
    assert row["open"] == first["open"].iloc[0]
    assert row["close"] == first["close"].iloc[-1]
    assert row["high"] == first["high"].max()
    assert row["low"] == first["low"].min()
    assert row["volume"] == pytest.approx(first["volume"].sum())


def test_incomplete_bucket_is_dropped_no_lookahead():
    df = make_ohlcv(16 * 2 + 5)  # 2 velas completas de 4h + 5 velas de la tercera
    out = resample_ohlcv(df, Timeframe.M15, Timeframe.H4)
    assert len(out) == 2


def test_bucket_with_gap_is_dropped():
    df = make_ohlcv(16 * 2)
    df = df.drop(df.index[20])
    out = resample_ohlcv(df, Timeframe.M15, Timeframe.H4)
    assert len(out) == 1


def test_daily_aligned_to_midnight_utc():
    df = make_ohlcv(96 * 2, start="2024-03-01")
    out = resample_ohlcv(df, Timeframe.M15, Timeframe.D1)
    assert [str(t.time()) for t in out.index] == ["00:00:00", "00:00:00"]


def test_cannot_downsample():
    with pytest.raises(ValueError):
        resample_ohlcv(make_ohlcv(10, Timeframe.H1), Timeframe.H1, Timeframe.M15)
