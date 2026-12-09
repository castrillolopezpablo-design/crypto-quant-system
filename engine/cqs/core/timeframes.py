"""Temporalidades soportadas y utilidades de tiempo (siempre UTC)."""

from __future__ import annotations

from enum import StrEnum

import pandas as pd


class Timeframe(StrEnum):
    M15 = "15m"
    H1 = "1h"
    H4 = "4h"
    D1 = "1d"

    @property
    def delta(self) -> pd.Timedelta:
        return _DELTAS[self]

    @property
    def pandas_freq(self) -> str:
        return _FREQS[self]

    @property
    def seconds(self) -> int:
        return int(self.delta.total_seconds())


_DELTAS: dict[Timeframe, pd.Timedelta] = {
    Timeframe.M15: pd.Timedelta(minutes=15),
    Timeframe.H1: pd.Timedelta(hours=1),
    Timeframe.H4: pd.Timedelta(hours=4),
    Timeframe.D1: pd.Timedelta(days=1),
}

_FREQS: dict[Timeframe, str] = {
    Timeframe.M15: "15min",
    Timeframe.H1: "1h",
    Timeframe.H4: "4h",
    Timeframe.D1: "1D",
}


def utc_now() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def last_closed_open_time(now: pd.Timestamp, tf: Timeframe) -> pd.Timestamp:
    """Hora de apertura de la última vela COMPLETAMENTE cerrada en `now`.

    Una vela que abre en t cubre [t, t + delta). Solo está cerrada cuando now >= t + delta.
    """
    now = to_utc(now)
    current_open = now.floor(tf.pandas_freq)
    return current_open - tf.delta


def to_utc(ts: pd.Timestamp | str | int) -> pd.Timestamp:
    if isinstance(ts, int):
        return pd.Timestamp(ts, unit="ms", tz="UTC")
    t = pd.Timestamp(ts)
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")
