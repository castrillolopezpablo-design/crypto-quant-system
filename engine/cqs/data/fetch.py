"""Descarga de históricos OHLCV.

- `fetch_ohlcv_history`: paginación genérica sobre cualquier exchange ccxt (Bitvavo, Kraken...).
- `binance_vision_monthly`: ficheros mensuales públicos de data.binance.vision, usados solo como
  fuente de investigación cuando el exchange operativo no ofrece historia larga por API.

Nunca se devuelven velas abiertas: solo velas cerradas en el momento de la descarga.
"""

from __future__ import annotations

import io
import logging
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from typing import Any, Literal, Protocol

import pandas as pd

from cqs.core.ohlcv import COLUMNS, empty_ohlcv, from_ccxt_rows, normalize
from cqs.core.timeframes import Timeframe, last_closed_open_time, to_utc, utc_now

log = logging.getLogger(__name__)


class OHLCVSource(Protocol):
    def fetch_ohlcv(
        self, symbol: str, timeframe: str, since: int | None = None, limit: int | None = None
    ) -> list[list[float]]: ...


class TransientError(Exception):
    """Error recuperable (red, rate limit)."""


def _is_transient(exc: BaseException) -> bool:
    try:
        import ccxt

        if isinstance(exc, ccxt.NetworkError | ccxt.RateLimitExceeded):
            return True
    except ImportError:  # pragma: no cover
        pass
    return isinstance(exc, TransientError | TimeoutError | ConnectionError)


def with_retries(
    fn: Callable[[], Any],
    retries: int = 5,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    for attempt in range(retries + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            if not _is_transient(exc) or attempt == retries:
                raise
            delay = base_delay * 2**attempt
            log.warning("error transitorio (%s), reintento %d en %.1fs", exc, attempt + 1, delay)
            sleep(delay)
    raise AssertionError("inalcanzable")  # pragma: no cover


def fetch_ohlcv_history(
    source: OHLCVSource,
    symbol: str,
    tf: Timeframe,
    since: pd.Timestamp | str,
    until: pd.Timestamp | str | None = None,
    page_limit: int = 1000,
    now: pd.Timestamp | None = None,
    sleep: Callable[[float], None] = time.sleep,
    pause: float = 0.0,
    max_pages: int = 100_000,
) -> pd.DataFrame:
    """Descarga [since, until] paginando hacia delante. Solo velas cerradas."""
    now = to_utc(now) if now is not None else utc_now()
    last_closed = last_closed_open_time(now, tf)
    end = min(to_utc(until), last_closed) if until is not None else last_closed
    cursor = int(to_utc(since).timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    frames: list[pd.DataFrame] = []
    for _ in range(max_pages):
        if cursor > end_ms:
            break
        c = cursor
        rows = with_retries(
            lambda: source.fetch_ohlcv(symbol, tf.value, since=c, limit=page_limit),  # noqa: B023
            sleep=sleep,
        )
        page = from_ccxt_rows(rows)
        page = page[page.index >= pd.Timestamp(cursor, unit="ms", tz="UTC")]
        if page.empty:
            # El exchange puede no tener datos en este tramo: saltamos una página de tiempo.
            cursor += page_limit * tf.seconds * 1000
            continue
        frames.append(page)
        cursor = int(page.index[-1].timestamp() * 1000) + tf.seconds * 1000
        if pause:
            sleep(pause)
    if not frames:
        return empty_ohlcv()
    df = normalize(pd.concat(frames))
    return df[df.index <= end]


BINANCE_VISION = "https://data.binance.vision/data/spot/monthly/klines"


def _parse_binance_csv(raw: bytes) -> pd.DataFrame:
    df = pd.read_csv(io.BytesIO(raw), header=None, usecols=range(6))
    if not str(df.iloc[0, 0]).strip().isdigit():  # cabecera opcional
        df = df.iloc[1:]
    ts = df[0].astype("int64")
    # Desde 2025 Binance publica los timestamps spot en microsegundos.
    unit: Literal["us", "ms"] = "us" if ts.iloc[0] > 10**14 else "ms"
    out = pd.DataFrame(
        df[[1, 2, 3, 4, 5]].astype("float64").to_numpy(),
        columns=list(COLUMNS),
        index=pd.DatetimeIndex(pd.to_datetime(ts.to_numpy(), unit=unit, utc=True), name="ts"),
    )
    return normalize(out)


def binance_vision_monthly(
    symbol: str,
    tf: Timeframe,
    start: str,
    end: str,
    fetch: Callable[[str], bytes] | None = None,
) -> pd.DataFrame:
    """Descarga meses [start, end] (formato YYYY-MM) de data.binance.vision."""

    def _default_fetch(url: str) -> bytes:
        with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310 (URL fija https)
            return bytes(r.read())

    fetch = fetch or _default_fetch
    pair = symbol.replace("/", "")
    frames = []
    for month in pd.period_range(start, end, freq="M"):
        name = f"{pair}-{tf.value}-{month.strftime('%Y-%m')}"
        url = f"{BINANCE_VISION}/{pair}/{tf.value}/{name}.zip"
        try:
            blob = fetch(url)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                log.info("no hay datos para %s", name)
                continue
            raise
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            frames.append(_parse_binance_csv(zf.read(f"{name}.csv")))
    if not frames:
        return empty_ohlcv()
    return normalize(pd.concat(frames))
