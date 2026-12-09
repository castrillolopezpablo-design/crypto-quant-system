"""Formato canónico de velas OHLCV.

Un DataFrame con índice `ts` (DatetimeIndex UTC = hora de APERTURA de la vela) y columnas
float64 open, high, low, close, volume, ordenado y sin duplicados.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import pandas as pd

COLUMNS: tuple[str, ...] = ("open", "high", "low", "close", "volume")


def empty_ohlcv() -> pd.DataFrame:
    idx = pd.DatetimeIndex([], tz="UTC", name="ts").as_unit("ns")
    return pd.DataFrame({c: pd.Series([], dtype="float64") for c in COLUMNS}, index=idx)


def from_ccxt_rows(rows: Iterable[Sequence[float]]) -> pd.DataFrame:
    """Convierte filas ccxt [ms, o, h, l, c, v] al formato canónico."""
    rows = list(rows)
    if not rows:
        return empty_ohlcv()
    df = pd.DataFrame(rows, columns=["ts", *COLUMNS])
    df["ts"] = pd.to_datetime(df["ts"].astype("int64"), unit="ms", utc=True)
    df = df.set_index("ts").astype("float64")
    return normalize(df)


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Ordena, elimina duplicados (se queda con la última versión) y fuerza tipos."""
    idx = pd.DatetimeIndex(df.index)
    idx = idx.tz_localize("UTC") if idx.tz is None else idx.tz_convert("UTC")
    df.index = idx.as_unit("ns")
    df.index.name = "ts"
    df = df[list(COLUMNS)].astype("float64")
    df = df[~df.index.duplicated(keep="last")]
    return df.sort_index()
