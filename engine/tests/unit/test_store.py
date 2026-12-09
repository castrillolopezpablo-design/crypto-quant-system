from cqs.core.timeframes import Timeframe
from cqs.data.store import ParquetStore
from tests.conftest import make_ohlcv


def test_upsert_is_idempotent_and_merges(tmp_path, ohlcv_15m):
    store = ParquetStore(tmp_path)
    store.upsert("bitvavo", "BTC/EUR", Timeframe.M15, ohlcv_15m.iloc[:1000])
    store.upsert("bitvavo", "BTC/EUR", Timeframe.M15, ohlcv_15m.iloc[900:])
    again = store.upsert("bitvavo", "BTC/EUR", Timeframe.M15, ohlcv_15m.iloc[900:])
    assert len(again) == 2000
    assert again.index.is_monotonic_increasing
    assert store.last_timestamp("bitvavo", "BTC/EUR", Timeframe.M15) == ohlcv_15m.index[-1]


def test_newer_value_wins(tmp_path):
    store = ParquetStore(tmp_path)
    df = make_ohlcv(10)
    store.upsert("x", "ETH/EUR", Timeframe.M15, df)
    fixed = df.iloc[[4]].copy()
    fixed["volume"] = 999.0
    out = store.upsert("x", "ETH/EUR", Timeframe.M15, fixed)
    assert out.iloc[4]["volume"] == 999.0


def test_missing_series_is_empty(tmp_path):
    store = ParquetStore(tmp_path)
    assert store.load("x", "BTC/EUR", Timeframe.H1).empty
    assert store.last_timestamp("x", "BTC/EUR", Timeframe.H1) is None
