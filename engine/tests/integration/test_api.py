import pandas as pd
import pytest
from fastapi.testclient import TestClient

from cqs.api.app import Settings, create_app, hash_token
from cqs.notify import LogNotifier
from cqs.paper.trader import PaperTrader, Quote
from cqs.persistence.store import StateStore
from cqs.risk import RiskLimits
from tests.integration.test_paper import P, series, up

LIMITS = str(
    __import__("pathlib").Path(__file__).resolve().parents[3] / "config" / "risk_limits.yaml"
)


@pytest.fixture
def client(tmp_path):
    url = f"sqlite:///{tmp_path}/s.db"
    tr = PaperTrader(StateStore(url), RiskLimits(), P, notifier=LogNotifier())
    closes = up()
    tr.step(
        pd.Timestamp("2026-03-02 00:10", tz="UTC"),
        {"BTC/EUR": series(closes)},
        {"BTC/EUR": Quote(closes[-1] * 0.9999, closes[-1] * 1.0001)},
    )
    s = Settings(
        db_url=url,
        limits_path=LIMITS,
        read_token_sha256=hash_token("leer"),
        admin_token_sha256=hash_token("admin"),
    )
    return TestClient(create_app(s))


R = {"Authorization": "Bearer leer"}
A = {"Authorization": "Bearer admin"}


def test_auth_required(client):
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/status", headers={"Authorization": "Bearer mal"}).status_code == 401
    assert client.get("/health").status_code == 200


def test_read_endpoints(client):
    st = client.get("/api/status", headers=R).json()
    assert st["mode"] == "paper" and st["open_positions"] == 1
    assert len(client.get("/api/positions", headers=R).json()) == 1
    assert len(client.get("/api/equity", headers=R).json()) == 1
    assert client.get("/api/decisions", headers=R).json()
    cfg = client.get("/api/config", headers=R).json()
    assert cfg["editable"] is False and cfg["risk_limits"]["leverage"] == 1


def test_kill_switch_needs_admin_and_is_audited(client):
    assert client.post("/api/kill", json={"who": "Pablo"}, headers=R).status_code == 403
    r = client.post("/api/kill", json={"who": "Pablo"}, headers=A)
    assert r.status_code == 200 and "kill_switch" in r.json()["halts"]
    dec = client.get("/api/decisions", headers=R).json()
    assert any(d["action"] == "kill_switch_on" and "Pablo" in d["detail"] for d in dec)
    assert client.post("/api/kill/off", json={"who": "Pablo"}, headers=A).json()["halts"] == []


def test_no_endpoint_can_change_limits_or_go_live(client):
    routes = {r.path for r in client.app.routes}
    assert not any(x in p for p in routes for x in ("limit", "live", "withdraw", "mode", "capital"))
    assert (
        client.post(
            "/api/resume", json={"who": "Pablo", "reason": "daily_lossX"}, headers=A
        ).status_code
        == 422
    )


def test_fail_closed_without_tokens(tmp_path):
    c = TestClient(create_app(Settings(db_url=f"sqlite:///{tmp_path}/x.db", limits_path=LIMITS)))
    assert c.get("/api/status", headers=R).status_code == 401
