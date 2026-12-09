import io
import urllib.error
import zipfile

import pandas as pd
import pytest

from cqs.core.timeframes import Timeframe
from cqs.data.fetch import TransientError, binance_vision_monthly, fetch_ohlcv_history, with_retries
from tests.conftest import make_ohlcv


class FakeExchange:
    """Imita ccxt.fetch_ohlcv sobre un DataFrame, con fallos transitorios opcionales."""

    def __init__(self, df: pd.DataFrame, fail_first: int = 0, max_limit: int = 300):
        self.df = df
        self.calls = 0
        self.fail_first = fail_first
        self.max_limit = max_limit

    def fetch_ohlcv(self, symbol, timeframe, since=None, limit=None):
        self.calls += 1
        if self.calls <= self.fail_first:
            raise TransientError("timeout simulado")
        start = pd.Timestamp(since, unit="ms", tz="UTC")
        sub = self.df[self.df.index >= start].iloc[: min(limit or 10**9, self.max_limit)]
        return [
            [int(ts.timestamp() * 1000), *row]
            for ts, row in zip(sub.index, sub.to_numpy(), strict=True)
        ]


def test_pagination_downloads_everything():
    df = make_ohlcv(1000)
    ex = FakeExchange(df, max_limit=300)
    now = df.index[-1] + pd.Timedelta(minutes=15)  # la última vela ya cerró
    out = fetch_ohlcv_history(
        ex, "BTC/EUR", Timeframe.M15, df.index[0], now=now, sleep=lambda s: None
    )
    assert len(out) == 1000
    pd.testing.assert_frame_equal(out, df, check_freq=False)
    assert ex.calls >= 4


def test_open_candle_never_returned():
    df = make_ohlcv(100)
    now = df.index[-1] + pd.Timedelta(minutes=5)  # última vela aún abierta
    out = fetch_ohlcv_history(FakeExchange(df), "BTC/EUR", Timeframe.M15, df.index[0], now=now)
    assert out.index[-1] == df.index[-2]


def test_retries_transient_errors():
    df = make_ohlcv(50)
    ex = FakeExchange(df, fail_first=2)
    sleeps = []
    now = df.index[-1] + pd.Timedelta(hours=1)
    out = fetch_ohlcv_history(
        ex, "BTC/EUR", Timeframe.M15, df.index[0], now=now, sleep=sleeps.append
    )
    assert len(out) == 50
    assert sleeps == [1.0, 2.0]


def test_non_transient_error_propagates():
    def boom():
        raise ValueError("bad symbol")

    with pytest.raises(ValueError):
        with_retries(boom, sleep=lambda s: None)


def test_skips_empty_history_segment():
    df = make_ohlcv(200, start="2024-06-01")
    now = df.index[-1] + pd.Timedelta(hours=1)
    out = fetch_ohlcv_history(
        FakeExchange(df), "BTC/EUR", Timeframe.M15, "2024-05-20", now=now, page_limit=500
    )
    assert len(out) == 200


def _zip_csv(name: str, rows: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(f"{name}.csv", "\n".join(rows))
    return buf.getvalue()


def test_binance_vision_parses_ms_and_us_and_skips_404():
    base = "1,2,0.5,1.5,10,0,0,0,0,0,0,0"
    jan_ms = 1704067200000  # 2024-01-01
    feb_us = 1738368000000000  # 2025-02-01 en microsegundos
    payloads = {
        "BTCEUR-1h-2024-01": _zip_csv("BTCEUR-1h-2024-01", [f"{jan_ms},{base}"]),
        "BTCEUR-1h-2025-02": _zip_csv("BTCEUR-1h-2025-02", [f"{feb_us},{base}"]),
    }

    def fetch(url: str) -> bytes:
        key = url.rsplit("/", 1)[1].removesuffix(".zip")
        if key not in payloads:
            raise urllib.error.HTTPError(url, 404, "nf", None, None)  # type: ignore[arg-type]
        return payloads[key]

    out = binance_vision_monthly("BTC/EUR", Timeframe.H1, "2024-01", "2025-02", fetch=fetch)
    assert list(out.index) == [
        pd.Timestamp("2024-01-01", tz="UTC"),
        pd.Timestamp("2025-02-01", tz="UTC"),
    ]
    assert out.iloc[0]["close"] == 1.5
