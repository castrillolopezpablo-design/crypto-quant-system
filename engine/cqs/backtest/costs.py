"""Modelo de costes de ejecución."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CostModel:
    taker_fee_pct: float = 0.25  # Bitvavo, nivel de volumen inicial (EUR)
    maker_fee_pct: float = 0.15
    spread_pct: float = 0.05  # spread completo; se paga la mitad en cada lado
    slippage_pct: float = 0.05  # por lado, adicional al spread
    min_order_quote: float = 5.0
    latency_bars: int = 1  # la señal al cierre se ejecuta en la apertura siguiente

    def buy_price(self, ref: float) -> float:
        return ref * (1 + (self.spread_pct / 2 + self.slippage_pct) / 100)

    def sell_price(self, ref: float) -> float:
        return ref * (1 - (self.spread_pct / 2 + self.slippage_pct) / 100)

    def fee(self, notional: float) -> float:
        return notional * self.taker_fee_pct / 100

    @property
    def roundtrip_pct(self) -> float:
        return 2 * self.taker_fee_pct + self.spread_pct + 2 * self.slippage_pct


BITVAVO = CostModel()
KRAKEN = CostModel(taker_fee_pct=0.80, maker_fee_pct=0.40)
