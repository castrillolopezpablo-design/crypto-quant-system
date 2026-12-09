from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from cqs.core.ohlcv import normalize
from cqs.core.timeframes import Timeframe


def make_ohlcv(
    n: int, tf: Timeframe = Timeframe.M15, start: str = "2024-01-01", seed: int = 7
) -> pd.DataFrame:
    """Paseo aleatorio geométrico con velas OHLC coherentes."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range(start, periods=n, freq=tf.pandas_freq, tz="UTC", name="ts")
    close = 40_000 * np.exp(np.cumsum(rng.normal(0, 0.003, n)))
    open_ = np.concatenate([close[:1], close[:-1]])
    spread = np.abs(rng.normal(0, 0.002, n)) * close
    high = np.maximum(open_, close) + spread
    low = np.minimum(open_, close) - spread
    vol = rng.uniform(1, 10, n)
    df = pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": vol}, index=idx
    )
    return normalize(df)


@pytest.fixture
def ohlcv_15m() -> pd.DataFrame:
    return make_ohlcv(2000)
