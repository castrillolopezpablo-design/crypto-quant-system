"""Integración: almacenar 15m -> construir 1h/4h/1d -> informe de volatilidad."""

import json

from cqs.core.timeframes import Timeframe
from cqs.data import cli
from cqs.data.store import ParquetStore
from tests.conftest import make_ohlcv


def test_build_and_report(tmp_path, capsys):
    store = ParquetStore(tmp_path)
    store.upsert("bitvavo", "BTC/EUR", Timeframe.M15, make_ohlcv(96 * 120))  # 120 días
    assert (
        cli.main(["--root", str(tmp_path), "build", "--exchange", "bitvavo", "--symbol", "BTC/EUR"])
        == 0
    )
    assert len(store.load("bitvavo", "BTC/EUR", Timeframe.D1)) == 120
    assert len(store.load("bitvavo", "BTC/EUR", Timeframe.H4)) == 720
    out_file = tmp_path / "report.json"
    capsys.readouterr()
    code = cli.main(
        [
            "--root",
            str(tmp_path),
            "report",
            "--exchange",
            "bitvavo",
            "--symbol",
            "BTC/EUR",
            "--cost",
            "0.6",
            "--out",
            str(out_file),
        ]
    )
    assert code == 0
    rep = json.loads(out_file.read_text())
    stats = {s["timeframe"]: s for s in rep["stats"]}
    # Con un paseo aleatorio la volatilidad por vela crece ~ raíz del tiempo
    assert stats["15m"]["std_bar_pct"] < stats["1h"]["std_bar_pct"] < stats["4h"]["std_bar_pct"]
    assert stats["15m"]["cost_over_std"] > stats["4h"]["cost_over_std"]
