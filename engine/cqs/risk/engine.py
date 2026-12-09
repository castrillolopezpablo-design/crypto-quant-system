"""Motor de riesgo independiente de las estrategias.

Recibe una intención de operación y el estado de la cuenta/mercado y devuelve una decisión
(aprobada con tamaño, o rechazada con motivos). Ninguna orden llega al exchange sin aprobación.
Las paradas críticas (drawdown máximo, errores de API, kill switch) persisten hasta que un humano
las levanta.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum

from cqs.risk.limits import RiskLimits


class HaltReason(StrEnum):
    KILL_SWITCH = "kill_switch"
    MAX_DRAWDOWN = "max_drawdown"
    API_ERRORS = "api_errors"
    DAILY_LOSS = "daily_loss"  # se levanta sola al cambiar de día UTC


@dataclass(frozen=True)
class OrderIntent:
    signal_id: str  # determinista: estrategia + símbolo + vela; base de la idempotencia
    strategy: str
    symbol: str
    entry_price: float
    stop_price: float
    expected_gross_R: float  # expectativa bruta por operación medida en validación (en R)


@dataclass(frozen=True)
class MarketState:
    symbol: str
    bid: float
    ask: float
    atr_pct: float
    bar_quote_volume: float  # volumen de la última vela en EUR
    data_lag_bars: int
    min_order_quote: float = 5.0
    qty_step: float = 1e-8
    taker_fee_pct: float = 0.25
    slippage_pct: float = 0.05

    @property
    def spread_pct(self) -> float:
        mid = (self.bid + self.ask) / 2
        return (self.ask - self.bid) / mid * 100

    @property
    def roundtrip_cost_pct(self) -> float:
        return 2 * self.taker_fee_pct + self.spread_pct + 2 * self.slippage_pct


@dataclass(frozen=True)
class Position:
    symbol: str
    strategy: str
    qty: float
    entry_price: float
    stop_price: float

    @property
    def notional(self) -> float:
        return self.qty * self.entry_price

    @property
    def open_risk(self) -> float:
        return max(0.0, self.qty * (self.entry_price - self.stop_price))


@dataclass
class AccountState:
    equity: float
    cash: float
    peak_equity: float
    day_start_equity: float
    positions: list[Position] = field(default_factory=list)
    processed_signal_ids: set[str] = field(default_factory=set)
    halts: set[HaltReason] = field(default_factory=set)
    consecutive_api_errors: int = 0
    correlations: dict[frozenset[str], float] = field(default_factory=dict)

    @property
    def drawdown_pct(self) -> float:
        return 0.0 if self.peak_equity <= 0 else (1 - self.equity / self.peak_equity) * 100

    @property
    def daily_pnl_pct(self) -> float:
        return (self.equity / self.day_start_equity - 1) * 100

    def exposure(self, symbol: str | None = None) -> float:
        return sum(p.notional for p in self.positions if symbol is None or p.symbol == symbol)


@dataclass(frozen=True)
class Decision:
    approved: bool
    qty: float = 0.0
    notional: float = 0.0
    risk_eur: float = 0.0
    net_expectancy_R: float = 0.0
    reasons: tuple[str, ...] = ()
    adjustments: tuple[str, ...] = ()


class RiskEngine:
    def __init__(self, limits: RiskLimits) -> None:
        self.limits = limits

    # --- circuit breakers -------------------------------------------------------------
    def update_breakers(self, acct: AccountState) -> None:
        L = self.limits
        if acct.peak_equity < acct.equity:
            acct.peak_equity = acct.equity
        if acct.drawdown_pct >= L.max_drawdown_pct:
            acct.halts.add(HaltReason.MAX_DRAWDOWN)
        if acct.daily_pnl_pct <= -L.max_daily_loss_pct:
            acct.halts.add(HaltReason.DAILY_LOSS)
        if acct.consecutive_api_errors >= L.max_consecutive_api_errors:
            acct.halts.add(HaltReason.API_ERRORS)

    def new_day(self, acct: AccountState) -> None:
        acct.day_start_equity = acct.equity
        acct.halts.discard(HaltReason.DAILY_LOSS)

    @staticmethod
    def human_resume(acct: AccountState, reason: HaltReason, confirmed_by: str) -> None:
        """Único camino para levantar una parada crítica: una persona identificada."""
        if not confirmed_by.strip():
            raise PermissionError("reanudar requiere identificar a la persona que lo autoriza")
        acct.halts.discard(reason)
        if reason is HaltReason.API_ERRORS:
            acct.consecutive_api_errors = 0
        if reason is HaltReason.MAX_DRAWDOWN:
            acct.peak_equity = acct.equity  # nueva referencia tras revisión humana

    # --- evaluación ---------------------------------------------------------------------
    def evaluate(self, intent: OrderIntent, acct: AccountState, mkt: MarketState) -> Decision:
        L = self.limits
        self.update_breakers(acct)
        reasons: list[str] = []
        adjustments: list[str] = []

        if acct.halts:
            reasons.append("operativa detenida: " + ", ".join(sorted(h.value for h in acct.halts)))
        if intent.signal_id in acct.processed_signal_ids:
            reasons.append("señal ya procesada (orden duplicada)")
        if any(p.symbol == intent.symbol for p in acct.positions):
            reasons.append(f"ya hay una posición abierta en {intent.symbol} (no se promedia)")
        if len(acct.positions) >= L.max_open_positions:
            reasons.append(f"máximo de {L.max_open_positions} posiciones abiertas")
        if mkt.data_lag_bars > L.max_data_lag_bars:
            reasons.append(f"datos desactualizados ({mkt.data_lag_bars} velas de retraso)")
        if mkt.bid <= 0 or mkt.ask <= 0 or mkt.ask < mkt.bid:
            reasons.append("cotización inválida")
        elif mkt.spread_pct > L.max_spread_pct:
            reasons.append(f"spread {mkt.spread_pct:.3f} % > {L.max_spread_pct} %")
        if mkt.atr_pct > L.max_atr_pct:
            reasons.append(f"volatilidad extrema (ATR {mkt.atr_pct:.1f} %)")
        if intent.strategy not in L.risk_per_trade_pct:
            reasons.append(f"estrategia {intent.strategy} sin límite de riesgo configurado")
        if not (0 < intent.stop_price < intent.entry_price):
            reasons.append("stop inválido: debe estar por debajo de la entrada")
        if reasons:
            return Decision(False, reasons=tuple(reasons))

        stop_dist_pct = (intent.entry_price - intent.stop_price) / intent.entry_price * 100
        cost_R = mkt.roundtrip_cost_pct / stop_dist_pct
        net_R = intent.expected_gross_R - cost_R
        if net_R < L.min_net_expectancy_R:
            return Decision(
                False,
                net_expectancy_R=net_R,
                reasons=(
                    f"comisiones hacen inviable la operación: expectativa neta {net_R:.2f} R "
                    f"(coste {cost_R:.2f} R) < {L.min_net_expectancy_R} R",
                ),
            )

        # --- position sizing dinámico ------------------------------------------------------
        risk_eur = acct.equity * L.risk_per_trade_pct[intent.strategy] / 100
        for p in acct.positions:
            rho = acct.correlations.get(frozenset({p.symbol, intent.symbol}), 0.0)
            if rho >= L.correlation_threshold:
                risk_eur *= L.correlated_size_factor
                adjustments.append(f"riesgo reducido por correlación {rho:.2f} con {p.symbol}")
                break
        per_unit_risk = (
            intent.entry_price
            - intent.stop_price
            + intent.entry_price * mkt.roundtrip_cost_pct / 200
        )
        qty = risk_eur / per_unit_risk
        notional = qty * intent.entry_price

        caps = {
            "exposición total": acct.equity * L.max_total_exposure_pct / 100 - acct.exposure(),
            "exposición por activo": acct.equity * L.max_exposure_per_asset_pct / 100
            - acct.exposure(intent.symbol),
            "liquidez": mkt.bar_quote_volume * L.max_participation_pct / 100,
            # Sin apalancamiento: nunca más que el efectivo disponible menos la comisión.
            "efectivo disponible": acct.cash / (1 + mkt.taker_fee_pct / 100),
        }
        for name, cap in caps.items():
            if notional > cap:
                notional = max(0.0, cap)
                adjustments.append(f"tamaño limitado por {name}")
        qty = math.floor(notional / intent.entry_price / mkt.qty_step) * mkt.qty_step
        notional = qty * intent.entry_price
        if notional < mkt.min_order_quote:
            return Decision(
                False,
                reasons=(f"tamaño {notional:.2f} € por debajo del mínimo {mkt.min_order_quote} €",),
                adjustments=tuple(adjustments),
            )
        return Decision(
            True,
            qty=qty,
            notional=notional,
            risk_eur=qty * per_unit_risk,
            net_expectancy_R=net_R,
            adjustments=tuple(adjustments),
        )

    def register_fill(self, acct: AccountState, intent: OrderIntent) -> None:
        acct.processed_signal_ids.add(intent.signal_id)
