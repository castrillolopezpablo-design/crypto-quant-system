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


def test_short_maintenance_gap_keeps_bucket_but_large_gap_drops_it():
    df = make_ohlcv(96 * 3)
    small = df.drop(df.index[96 + 10 : 96 + 18])  # 2 h sin velas el segundo día
    out = resample_ohlcv(small, Timeframe.M15, Timeframe.D1)
    assert len(out) == 3
    assert out.iloc[1]["volume"] < resample_ohlcv(df, Timeframe.M15, Timeframe.D1).iloc[1]["volume"]
    big = df.drop(df.index[96 : 96 + 40])  # 10 h sin velas
    assert len(resample_ohlcv(big, Timeframe.M15, Timeframe.D1)) == 2


def test_last_bucket_requires_elapsed_interval_even_with_coverage():
    df = make_ohlcv(16 + 15)  # la segunda vela de 4h tiene 15/16 velas y aún no ha terminado
    out = resample_ohlcv(df, Timeframe.M15, Timeframe.H4)
    assert len(out) == 1


def test_daily_aligned_to_midnight_utc():
    df = make_ohlcv(96 * 2, start="2024-03-01")
    out = resample_ohlcv(df, Timeframe.M15, Timeframe.D1)
    assert [str(t.time()) for t in out.index] == ["00:00:00", "00:00:00"]


def test_cannot_downsample():
    with pytest.raises(ValueError):
        resample_ohlcv(make_ohlcv(10, Timeframe.H1), Timeframe.H1, Timeframe.M15)
