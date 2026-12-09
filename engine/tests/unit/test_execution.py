import pytest

from cqs.execution.adapter import (
    CcxtAdapter,
    LiveAuthorization,
    LiveNotAuthorized,
    reconcile,
)

AUTH = LiveAuthorization("Pablo", "2027-02-01T10:00:00Z", 50.0)


class FakeCcxt:
    def __init__(self):
        self.orders = {}
        self.created = 0

    def fetch_open_orders(self, symbol):
        return [o for o in self.orders.values() if o["status"] == "open"]

    def fetch_order(self, oid, symbol, params):
        o = self.orders.get(params["clientOrderId"])
        if o is None:
            raise Exception("order not found")
        return o

    def amount_to_precision(self, symbol, qty):
        return f"{qty:.8f}"

    def create_order(self, symbol, type_, side, qty, price, params):
        self.created += 1
        o = {
            "id": str(self.created),
            "clientOrderId": params["clientOrderId"],
            "status": "closed",
            "filled": qty,
            "average": 100.0,
            "fee": {"cost": 0.1},
        }
        self.orders[params["clientOrderId"]] = o
        return o

    def withdraw(self, *a, **k):  # existe en ccxt: nunca debe ser accesible
        raise AssertionError("no debería llamarse")

    def fetch_balance(self):
        return {"total": {"EUR": 400.0, "BTC": 0.001, "ETH": 0.0}}


def test_starts_without_live_unless_authorized():
    with pytest.raises(LiveNotAuthorized):
        CcxtAdapter(FakeCcxt(), None)
    with pytest.raises(LiveNotAuthorized):
        CcxtAdapter(FakeCcxt(), LiveAuthorization(" ", "", 50))


def test_withdraw_is_blocked():
    a = CcxtAdapter(FakeCcxt(), AUTH)
    with pytest.raises(PermissionError):
        a.x.withdraw("BTC", 1, "addr")
    with pytest.raises(PermissionError):
        a.x.transfer("BTC", 1, "spot", "funding")


def test_order_is_idempotent_by_client_id():
    fake = FakeCcxt()
    a = CcxtAdapter(fake, AUTH)
    r1 = a.create_market_order("BTC/EUR", "buy", 0.001, "tf:BTC/EUR:2027-02-01:buy")
    r2 = a.create_market_order("BTC/EUR", "buy", 0.001, "tf:BTC/EUR:2027-02-01:buy")
    assert fake.created == 1 and r1.exchange_id == r2.exchange_id
    assert r1.filled == pytest.approx(0.001) and r1.fee_quote == 0.1


def test_reconcile_detects_mismatch():
    a = CcxtAdapter(FakeCcxt(), AUTH)
    assert reconcile({"BTC": 0.001}, a.balances()) == []
    mm = reconcile({"BTC": 0.002, "ETH": 0.5}, a.balances())
    assert {m.asset for m in mm} == {"BTC", "ETH"}
