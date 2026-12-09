"""Validación de datos de mercado.

Regla del sistema: no se opera con datos incorrectos o desactualizados. Este módulo detecta
problemas; quien llama decide (el motor de riesgo bloquea la operativa si `ok` es False).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from cqs.core.ohlcv import COLUMNS
from cqs.core.timeframes import Timeframe, last_closed_open_time, to_utc


@dataclass(frozen=True)
class Gap:
    start: pd.Timestamp  # primera vela que falta
    end: pd.Timestamp  # última vela que falta
    missing_bars: int


@dataclass
class ValidationReport:
    timeframe: Timeframe
    rows: int
    first: pd.Timestamp | None
    last: pd.Timestamp | None
    duplicates: int = 0
    unsorted: bool = False
    misaligned: int = 0
    nan_rows: int = 0
    non_positive_prices: int = 0
    negative_volume: int = 0
    ohlc_inconsistent: int = 0
    gaps: list[Gap] = field(default_factory=list)
    return_outliers: int = 0
    zero_volume_bars: int = 0

    @property
    def missing_bars(self) -> int:
        return sum(g.missing_bars for g in self.gaps)

    @property
    def hard_errors(self) -> list[str]:
        """Errores que invalidan los datos para operar o hacer backtest."""
        errs: list[str] = []
        if self.duplicates:
            errs.append(f"{self.duplicates} timestamps duplicados")
        if self.unsorted:
            errs.append("índice no ordenado")
        if self.misaligned:
            errs.append(f"{self.misaligned} velas no alineadas con {self.timeframe}")
        if self.nan_rows:
            errs.append(f"{self.nan_rows} filas con NaN")
        if self.non_positive_prices:
            errs.append(f"{self.non_positive_prices} precios <= 0")
        if self.negative_volume:
            errs.append(f"{self.negative_volume} volúmenes negativos")
        if self.ohlc_inconsistent:
            errs.append(f"{self.ohlc_inconsistent} velas con high/low incoherentes")
        return errs

    @property
    def warnings(self) -> list[str]:
        w: list[str] = []
        if self.gaps:
            w.append(f"{len(self.gaps)} huecos, {self.missing_bars} velas ausentes")
        if self.return_outliers:
            w.append(f"{self.return_outliers} retornos atípicos (revisar)")
        if self.zero_volume_bars:
            w.append(f"{self.zero_volume_bars} velas con volumen 0")
        return w

    @property
    def ok(self) -> bool:
        return not self.hard_errors

    def summary(self) -> str:
        head = (
            f"[{self.timeframe}] {self.rows} velas {self.first} -> {self.last}: "
            f"{'OK' if self.ok else 'ERROR'}"
        )
        lines = [head, *(f"  ERROR: {e}" for e in self.hard_errors)]
        lines += [f"  aviso: {w}" for w in self.warnings]
        return "\n".join(lines)


def find_gaps(index: pd.DatetimeIndex, tf: Timeframe) -> list[Gap]:
    if len(index) < 2:
        return []
    diffs = index[1:] - index[:-1]
    gaps: list[Gap] = []
    for i in map(int, (diffs > tf.delta).nonzero()[0]):
        ts, d = index[i + 1], diffs[i]
        missing = int(d / tf.delta) - 1
        start = index[i] + tf.delta
        gaps.append(Gap(start=start, end=ts - tf.delta, missing_bars=missing))
    return gaps


def validate_ohlcv(
    df: pd.DataFrame,
    tf: Timeframe,
    outlier_sigma: float = 12.0,
) -> ValidationReport:
    """Comprueba integridad estructural y coherencia de las velas."""
    idx = pd.DatetimeIndex(df.index)
    rep = ValidationReport(
        timeframe=tf,
        rows=len(df),
        first=idx[0] if len(df) else None,
        last=idx[-1] if len(df) else None,
    )
    if df.empty:
        return rep
    missing_cols = [c for c in COLUMNS if c not in df.columns]
    if missing_cols:
        raise ValueError(f"faltan columnas: {missing_cols}")

    rep.duplicates = int(idx.duplicated().sum())
    rep.unsorted = not idx.is_monotonic_increasing
    rep.misaligned = int((idx != idx.floor(tf.pandas_freq)).sum())
    rep.nan_rows = int(df[list(COLUMNS)].isna().any(axis=1).sum())

    o, h, l_, c, v = (df[k] for k in COLUMNS)
    rep.non_positive_prices = int(((o <= 0) | (h <= 0) | (l_ <= 0) | (c <= 0)).sum())
    rep.negative_volume = int((v < 0).sum())
    eps = 1e-9
    bad = (h + eps < np.maximum(o, c)) | (l_ - eps > np.minimum(o, c)) | (h + eps < l_)
    rep.ohlc_inconsistent = int(bad.sum())
    rep.zero_volume_bars = int((v == 0).sum())

    clean = df[~idx.duplicated(keep="last")].sort_index()
    rep.gaps = find_gaps(pd.DatetimeIndex(clean.index), tf)

    # Atípicos: |log-retorno| mayor que outlier_sigma desviaciones robustas (MAD).
    closes = clean["close"][clean["close"] > 0]
    lr = np.log(closes).diff().dropna()
    if len(lr) > 30:
        med = lr.median()
        mad = (lr - med).abs().median() * 1.4826
        if mad > 0:
            rep.return_outliers = int(((lr - med).abs() > outlier_sigma * mad).sum())
    return rep


def staleness_bars(last_open: pd.Timestamp, now: pd.Timestamp, tf: Timeframe) -> int:
    """Cuántas velas cerradas faltan entre la última disponible y la última que debería haber."""
    expected = last_closed_open_time(now, tf)
    lag = expected - to_utc(last_open)
    return max(0, int(lag / tf.delta))


def is_stale(
    last_open: pd.Timestamp | None, now: pd.Timestamp, tf: Timeframe, max_lag_bars: int = 1
) -> bool:
    """True si los datos están desactualizados y NO se debe operar con ellos."""
    if last_open is None:
        return True
    return staleness_bars(last_open, now, tf) > max_lag_bars
