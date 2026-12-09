import pandas as pd

from cqs.core.timeframes import Timeframe, last_closed_open_time, to_utc


def test_last_closed_candle_excludes_open_candle():
    now = pd.Timestamp("2026-01-01 10:07", tz="UTC")
    assert last_closed_open_time(now, Timeframe.M15) == pd.Timestamp("2026-01-01 09:45", tz="UTC")
    assert last_closed_open_time(now, Timeframe.H4) == pd.Timestamp("2026-01-01 04:00", tz="UTC")
    assert last_closed_open_time(now, Timeframe.D1) == pd.Timestamp("2025-12-31", tz="UTC")


def test_exact_boundary_counts_as_closed():
    now = pd.Timestamp("2026-01-01 10:00", tz="UTC")
    assert last_closed_open_time(now, Timeframe.H1) == pd.Timestamp("2026-01-01 09:00", tz="UTC")


def test_to_utc_from_ms_and_naive():
    assert to_utc(0) == pd.Timestamp("1970-01-01", tz="UTC")
    assert to_utc("2026-01-01").tzinfo is not None
