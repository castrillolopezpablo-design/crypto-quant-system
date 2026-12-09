"""Capa de adaptador de exchange.

El motor solo habla con `ExchangeAdapter`; cambiar de proveedor = otro adaptador.
Decisiones de seguridad:
- La interfaz NO tiene métodos de retirada ni de transferencia, y `CcxtAdapter` bloquea el acceso
  a cualquier método del cliente ccxt que no esté en una lista blanca.
- Las órdenes llevan `client_order_id` determinista; antes de crear se consulta si ya existe
  (idempotencia ante timeouts y reinicios).
- Solo se instancia en modo LIVE con una autorización humana explícita registrada.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Literal, Protocol

log = logging.getLogger("cqs.execution")

Side = Literal["buy", "sell"]


@dataclass(frozen=True)
class OrderResult:
    client_order_id: str
    exchange_id: str
    status: str  # open | closed | canceled | rejected
    filled: float
    average: float | None
    fee_quote: float


class ExchangeAdapter(Protocol):
    def balances(self) -> dict[str, float]: ...
    def quote(self, symbol: str) -> tuple[float, float]: ...
    def create_market_order(
        self, symbol: str, side: Side, qty: float, client_order_id: str
    ) -> OrderResult: ...
    def create_stop_order(
        self, symbol: str, qty: float, stop_price: float, client_order_id: str
    ) -> OrderResult: ...
    def cancel(self, symbol: str, client_order_id: str) -> None: ...
    def find_order(self, symbol: str, client_order_id: str) -> OrderResult | None: ...


class LiveNotAuthorized(PermissionError):
    pass


_CCXT_ALLOWED = frozenset(
    {
        "load_markets",
        "fetch_balance",
        "fetch_ticker",
        "fetch_ohlcv",
        "create_order",
        "cancel_order",
        "fetch_order",
        "fetch_open_orders",
        "fetch_my_trades",
        "markets",
        "amount_to_precision",
        "price_to_precision",
        "id",
    }
)


class _Guarded:
    """Envuelve el cliente ccxt y bloquea todo lo que no esté en la lista blanca."""

    def __init__(self, client: Any) -> None:
        object.__setattr__(self, "_c", client)

    def __getattr__(self, name: str) -> Any:
        if name not in _CCXT_ALLOWED:
            raise PermissionError(f"método de exchange no permitido: {name}")
        return getattr(object.__getattribute__(self, "_c"), name)


@dataclass(frozen=True)
class LiveAuthorization:
    authorized_by: str
    authorized_at: str
    max_capital_eur: float

    def validate(self) -> None:
        if len(self.authorized_by.strip()) < 2 or not self.authorized_at:
            raise LiveNotAuthorized("falta la autorización humana explícita para LIVE")
        if self.max_capital_eur <= 0:
            raise LiveNotAuthorized("capital autorizado inválido")


class CcxtAdapter:
    def __init__(self, client: Any, authorization: LiveAuthorization | None) -> None:
        if authorization is None:
            raise LiveNotAuthorized("el sistema arranca en PAPER; LIVE requiere autorización")
        authorization.validate()
        self.auth = authorization
        self.x = _Guarded(client)

    def balances(self) -> dict[str, float]:
        b = self.x.fetch_balance()
        return {k: float(v) for k, v in b.get("total", {}).items() if v}

    def quote(self, symbol: str) -> tuple[float, float]:
        t = self.x.fetch_ticker(symbol)
        return float(t["bid"]), float(t["ask"])

    def find_order(self, symbol: str, client_order_id: str) -> OrderResult | None:
        for o in self.x.fetch_open_orders(symbol):
            if o.get("clientOrderId") == client_order_id:
                return self._result(o, client_order_id)
        try:
            o = self.x.fetch_order(None, symbol, {"clientOrderId": client_order_id})
        except Exception:  # noqa: BLE001 - el exchange responde "no existe" con un error
            return None
        return self._result(o, client_order_id) if o else None

    def create_market_order(
        self, symbol: str, side: Side, qty: float, client_order_id: str
    ) -> OrderResult:
        existing = self.find_order(symbol, client_order_id)
        if existing is not None:
            log.warning("orden %s ya existía: no se duplica", client_order_id)
            return existing
        o = self.x.create_order(
            symbol,
            "market",
            side,
            float(self.x.amount_to_precision(symbol, qty)),
            None,
            {"clientOrderId": client_order_id},
        )
        return self._result(o, client_order_id)

    def create_stop_order(
        self, symbol: str, qty: float, stop_price: float, client_order_id: str
    ) -> OrderResult:
        existing = self.find_order(symbol, client_order_id)
        if existing is not None:
            return existing
        o = self.x.create_order(
            symbol,
            "stopLoss",
            "sell",
            float(self.x.amount_to_precision(symbol, qty)),
            None,
            {
                "clientOrderId": client_order_id,
                "triggerPrice": stop_price,
                "triggerType": "price",
                "triggerReference": "lastTrade",
            },
        )
        return self._result(o, client_order_id)

    def cancel(self, symbol: str, client_order_id: str) -> None:
        o = self.find_order(symbol, client_order_id)
        if o is not None and o.status == "open":
            self.x.cancel_order(o.exchange_id, symbol)

    @staticmethod
    def _result(o: dict[str, Any], coid: str) -> OrderResult:
        fee = o.get("fee") or {}
        return OrderResult(
            client_order_id=coid,
            exchange_id=str(o.get("id", "")),
            status=str(o.get("status", "open")),
            filled=float(o.get("filled") or 0.0),
            average=float(o["average"]) if o.get("average") else None,
            fee_quote=float(fee.get("cost") or 0.0),
        )


@dataclass(frozen=True)
class Mismatch:
    asset: str
    expected: float
    actual: float


def reconcile(
    expected_positions: dict[str, float], balances: dict[str, float], tolerance: float = 0.005
) -> list[Mismatch]:
    """Compara posiciones del estado local con saldos reales del exchange (por activo base).

    Cualquier diferencia mayor que la tolerancia relativa bloquea nuevas operaciones hasta revisión.
    """
    out = []
    assets = set(expected_positions) | {a for a in balances if a not in {"EUR"}}
    for a in sorted(assets):
        exp, act = expected_positions.get(a, 0.0), balances.get(a, 0.0)
        ref = max(abs(exp), 1e-12)
        if abs(act - exp) / ref > tolerance and abs(act - exp) > 1e-8:
            out.append(Mismatch(a, exp, act))
    return out
