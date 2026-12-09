import json

import pandas as pd

from cqs.notify import LogNotifier
from cqs.paper import snapshot
from cqs.paper.trader import PaperTrader, Quote
from cqs.persistence.store import StateStore
from cqs.risk import RiskLimits
from tests.integration.test_api import LIMITS
from tests.integration.test_paper import P, series, up


def test_snapshot_matches_api_shape(tmp_path):
    url = f"sqlite:///{tmp_path}/s.db"
    tr = PaperTrader(StateStore(url), RiskLimits(), P, notifier=LogNotifier())
    c = up()
    tr.step(
        pd.Timestamp("2026-03-02 00:10", tz="UTC"),
        {"BTC/EUR": series(c)},
        {"BTC/EUR": Quote(c[-1] * 0.9999, c[-1] * 1.0001)},
    )
    out = tmp_path / "snap.json"
    snapshot.main(
        [
            "--db",
            url,
            "--limits",
            LIMITS,
            "--name",
            "doge",
            "--symbols",
            "DOGE/EUR",
            "--out",
            str(out),
        ]
    )
    s = json.loads(out.read_text())
    assert s["name"] == "doge" and s["status"]["mode"] == "paper"
    assert s["status"]["open_positions"] == 1 and len(s["positions"]) == 1
    assert len(s["equity"]) == 1 and s["decisions"]
    assert s["config"]["symbols"] == ["DOGE/EUR"] and s["config"]["editable"] is False


def test_snapshot_without_state(tmp_path):
    s = snapshot.build_snapshot(f"sqlite:///{tmp_path}/v.db", LIMITS, "x", ("BTC/EUR",))
    assert s["status"] is None and s["positions"] == []
