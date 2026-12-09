import pandas as pd

from cqs.core.timeframes import Timeframe
from cqs.data.validation import find_gaps, is_stale, staleness_bars, validate_ohlcv
from tests.conftest import make_ohlcv


def test_clean_data_is_ok(ohlcv_15m):
    rep = validate_ohlcv(ohlcv_15m, Timeframe.M15)
    assert rep.ok, rep.summary()
    assert not rep.gaps
    assert rep.rows == 2000


def test_detects_gap_size_and_position(ohlcv_15m):
    df = ohlcv_15m.drop(ohlcv_15m.index[100:105])
    gaps = find_gaps(df.index, Timeframe.M15)
    assert len(gaps) == 1
    assert gaps[0].missing_bars == 5
    assert gaps[0].start == ohlcv_15m.index[100]
    assert gaps[0].end == ohlcv_15m.index[104]
    rep = validate_ohlcv(df, Timeframe.M15)
    assert rep.ok  # un hueco es aviso, no error duro
    assert rep.missing_bars == 5


def test_duplicates_and_unsorted_are_hard_errors(ohlcv_15m):
    df = pd.concat([ohlcv_15m, ohlcv_15m.iloc[[10]]])
    rep = validate_ohlcv(df, Timeframe.M15)
    assert not rep.ok
    assert rep.duplicates == 1
    assert rep.unsorted


def test_incoherent_ohlc_detected(ohlcv_15m):
    df = ohlcv_15m.copy()
    df.iloc[5, df.columns.get_loc("high")] = df.iloc[5]["low"] - 1
    df.iloc[6, df.columns.get_loc("close")] = -1
    rep = validate_ohlcv(df, Timeframe.M15)
    assert rep.ohlc_inconsistent >= 1
    assert rep.non_positive_prices == 1
    assert not rep.ok


def test_misaligned_timestamp_detected(ohlcv_15m):
    df = ohlcv_15m.copy()
    df.index = df.index.where(df.index != df.index[3], df.index[3] + pd.Timedelta(minutes=1))
    rep = validate_ohlcv(df, Timeframe.M15)
    assert rep.misaligned == 1
    assert not rep.ok


def test_nan_detected(ohlcv_15m):
    df = ohlcv_15m.copy()
    df.iloc[7, 0] = float("nan")
    assert validate_ohlcv(df, Timeframe.M15).nan_rows == 1


def test_outlier_return_flagged():
    df = make_ohlcv(500)
    df.iloc[300, df.columns.get_loc("close")] *= 1.5
    df.iloc[300, df.columns.get_loc("high")] = df.iloc[300]["close"]
    rep = validate_ohlcv(df, Timeframe.M15)
    assert rep.return_outliers >= 1


def test_staleness():
    now = pd.Timestamp("2026-01-01 10:07", tz="UTC")
    fresh = pd.Timestamp("2026-01-01 09:45", tz="UTC")
    assert staleness_bars(fresh, now, Timeframe.M15) == 0
    assert not is_stale(fresh, now, Timeframe.M15)
    old = pd.Timestamp("2026-01-01 09:00", tz="UTC")
    assert staleness_bars(old, now, Timeframe.M15) == 3
    assert is_stale(old, now, Timeframe.M15, max_lag_bars=1)
    assert is_stale(None, now, Timeframe.M15)


def test_empty_frame_report():
    rep = validate_ohlcv(make_ohlcv(0), Timeframe.H1)
    assert rep.rows == 0 and rep.ok
