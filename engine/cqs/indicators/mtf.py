"""Alineación multi-temporalidad sin look-ahead."""

from __future__ import annotations

import pandas as pd

from cqs.core.timeframes import Timeframe


def align_higher(
    higher: pd.DataFrame | pd.Series,
    higher_tf: Timeframe,
    lower_index: pd.DatetimeIndex,
    lower_tf: Timeframe,
) -> pd.DataFrame:
    """Lleva valores de una temporalidad superior al índice de una inferior.

    La vela superior que abre en T está disponible desde su cierre (T + delta). Una decisión en la
    vela inferior que abre en t se toma en su cierre (t + delta_inf). Se usa la última vela superior
    con cierre <= cierre de la inferior.
    """
    hdf = higher.to_frame() if isinstance(higher, pd.Series) else higher
    left = pd.DataFrame({"_close_time": lower_index + lower_tf.delta}, index=lower_index)
    right = hdf.copy()
    right["_close_time"] = pd.DatetimeIndex(right.index) + higher_tf.delta
    merged = pd.merge_asof(
        left.reset_index(), right.reset_index(drop=True), on="_close_time", direction="backward"
    ).set_index(lower_index.name or "ts")
    merged.index = lower_index
    return merged.drop(columns=["_close_time"])
