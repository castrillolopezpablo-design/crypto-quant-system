"""Backtester por eventos sobre velas de 4h.

Reglas de simulación (conservadoras):
- La señal se calcula al cierre de la vela t y se ejecuta en la apertura de t+1 (latencia).
- Compra/venta con spread, slippage y comisión taker.
- Stop: si el mínimo de la vela toca el stop se sale al stop; si la vela abre por debajo
  (hueco), se sale a la apertura. Si en la misma vela se tocan stop y objetivo, se asume stop.
- El trailing stop se actualiza al cierre y solo sube.
- El tamaño lo decide el mismo RiskEngine que en real (sizing, exposición, liquidez, mínimos).
  La cantidad nunca supera el 1 % del volumen de la vela (llenado parcial por liquidez).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from cqs.backtest.costs import BITVAVO, CostModel
from cqs.risk import AccountState, MarketState, OrderIntent, Position, RiskEngine, RiskLimits


@dataclass
class Trade:
    strategy: str
    symbol: str
    entry_time: pd.Timestamp
    entry_price: float
    qty: float
    initial_stop: float
    exit_time: pd.Timestamp | None = None
    exit_price: float = math.nan
    exit_reason: str = ""
    fees: float = 0.0
    regime: str = ""
    bars_held: int = 0

    @property
    def risk_eur(self) -> float:
        return self.qty * (self.entry_price - self.initial_stop)

    @property
    def pnl(self) -> float:
        return self.qty * (self.exit_price - self.entry_price) - self.fees

    @property
    def r_multiple(self) -> float:
        return self.pnl / self.risk_eur if self.risk_eur > 0 else 0.0


@dataclass
class BacktestResult:
    trades: list[Trade]
    equity: pd.Series  # equity al cierre de cada vela
    initial_equity: float
    rejected: dict[str, int] = field(default_factory=dict)

    def trades_frame(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "strategy": t.strategy,
                    "symbol": t.symbol,
                    "entry_time": t.entry_time,
                    "exit_time": t.exit_time,
                    "entry": t.entry_price,
                    "exit": t.exit_price,
                    "qty": t.qty,
                    "pnl": t.pnl,
                    "fees": t.fees,
                    "R": t.r_multiple,
                    "reason": t.exit_reason,
                    "regime": t.regime,
                    "bars": t.bars_held,
                }
                for t in self.trades
            ]
        )


def run_backtest(
    bars: pd.DataFrame,
    signals: pd.DataFrame,
    strategy: str,
    symbol: str,
    initial_equity: float = 500.0,
    costs: CostModel = BITVAVO,
    limits: RiskLimits | None = None,
    expected_gross_R: float = 10.0,
    halt_on_breakers: bool = False,
    start: pd.Timestamp | None = None,
    end: pd.Timestamp | None = None,
) -> BacktestResult:
    """Simula una estrategia en un símbolo. `expected_gross_R` alto = medir la ventaja bruta
    sin el filtro de expectativa (que en real usa la expectativa medida en validación)."""
    limits = limits or RiskLimits()
    engine = RiskEngine(limits)
    if start is not None or end is not None:
        mask = np.ones(len(bars), dtype=bool)
        if start is not None:
            mask &= bars.index >= start
        if end is not None:
            mask &= bars.index < end
        bars, signals = bars[mask], signals[mask]
    o = bars["open"].to_numpy()
    h = bars["high"].to_numpy()
    lo = bars["low"].to_numpy()
    c = bars["close"].to_numpy()
    v = bars["volume"].to_numpy()
    idx = bars.index
    s_entry = signals["entry"].to_numpy(dtype=bool)
    s_stop = signals["stop"].to_numpy(dtype=float)
    s_tp = signals["take_profit"].to_numpy(dtype=float)
    s_exit = signals["exit"].to_numpy(dtype=bool)
    s_trail = signals["trail_atr"].to_numpy(dtype=float)
    s_atr = signals["atr"].to_numpy(dtype=float)
    s_maxb = signals["max_bars"].to_numpy(dtype=float)
    s_level = signals["entry_level"].to_numpy(dtype=float)
    s_fail = signals["fail_bars"].to_numpy(dtype=float)
    s_regime = signals["regime"].to_numpy()

    acct = AccountState(
        equity=initial_equity,
        cash=initial_equity,
        peak_equity=initial_equity,
        day_start_equity=initial_equity,
    )
    trades: list[Trade] = []
    rejected: dict[str, int] = {}
    equity = np.empty(len(bars))
    pos: Trade | None = None
    stop = tp = math.nan
    trail_k = math.nan
    max_bars = math.nan
    level = math.nan
    fail_bars = math.nan
    pending_entry: int | None = None  # índice de la vela de señal
    pending_exit = ""
    current_day = idx[0].normalize() if len(idx) else None

    def close_position(i: int, ref_price: float, reason: str) -> None:
        nonlocal pos
        assert pos is not None
        px = costs.sell_price(ref_price)
        notional = pos.qty * px
        fee = costs.fee(notional)
        pos.exit_price, pos.exit_time, pos.exit_reason = px, idx[i], reason
        pos.fees += fee
        acct.cash += notional - fee
        acct.positions = []
        trades.append(pos)
        pos = None

    for i in range(len(bars)):
        day = idx[i].normalize()
        if day != current_day:
            current_day = day
            engine.new_day(acct)
            if not halt_on_breakers:
                acct.halts.clear()

        # 1) Órdenes pendientes en la apertura (latencia de una vela).
        if pos is not None and pending_exit:
            close_position(i, o[i], pending_exit)
            pending_exit = ""
        if pos is None and pending_entry is not None:
            j = pending_entry
            pending_entry = None
            ref = o[i]
            entry_px = costs.buy_price(ref)
            mkt = MarketState(
                symbol=symbol,
                bid=ref * (1 - costs.spread_pct / 200),
                ask=ref * (1 + costs.spread_pct / 200),
                atr_pct=s_atr[j] / c[j] * 100,
                bar_quote_volume=v[j] * c[j],
                data_lag_bars=0,
                min_order_quote=costs.min_order_quote,
                taker_fee_pct=costs.taker_fee_pct,
                slippage_pct=costs.slippage_pct,
            )
            intent = OrderIntent(
                signal_id=f"{strategy}:{symbol}:{idx[j].isoformat()}",
                strategy=strategy,
                symbol=symbol,
                entry_price=entry_px,
                stop_price=s_stop[j],
                expected_gross_R=expected_gross_R,
            )
            if not halt_on_breakers:
                acct.halts.clear()
            d = engine.evaluate(intent, acct, mkt)
            if d.approved:
                engine.register_fill(acct, intent)
                fee = costs.fee(d.notional)
                acct.cash -= d.notional + fee
                pos = Trade(
                    strategy,
                    symbol,
                    idx[i],
                    entry_px,
                    d.qty,
                    s_stop[j],
                    fees=fee,
                    regime=str(s_regime[j]),
                )
                acct.positions = [Position(symbol, strategy, d.qty, entry_px, s_stop[j])]
                stop, tp = s_stop[j], s_tp[j]
                trail_k, max_bars = s_trail[j], s_maxb[j]
                level, fail_bars = s_level[j], s_fail[j]
            else:
                key = d.reasons[0].split(":")[0][:60] if d.reasons else "?"
                rejected[key] = rejected.get(key, 0) + 1

        # 2) Gestión intravela de la posición.
        if pos is not None:
            if o[i] <= stop:
                close_position(i, o[i], "stop (hueco)")
            elif lo[i] <= stop:
                close_position(i, stop, "stop")
            elif not math.isnan(tp) and h[i] >= tp:
                close_position(i, tp, "objetivo")

        # 3) Al cierre: trailing, salidas de la estrategia y nuevas señales.
        if pos is not None:
            pos.bars_held += 1
            if not math.isnan(trail_k) and not math.isnan(s_atr[i]):
                stop = max(stop, c[i] - trail_k * s_atr[i])
            if s_exit[i]:
                pending_exit = "salida estrategia"
            elif not math.isnan(max_bars) and pos.bars_held >= max_bars:
                pending_exit = "tiempo"
            elif not math.isnan(fail_bars) and pos.bars_held <= fail_bars and c[i] < level:
                pending_exit = "ruptura fallida"
        elif s_entry[i] and i + costs.latency_bars < len(bars):
            pending_entry = i

        mark = pos.qty * c[i] if pos is not None else 0.0
        acct.equity = acct.cash + mark
        engine.update_breakers(acct)
        equity[i] = acct.equity

    if pos is not None:
        close_position(len(bars) - 1, c[-1], "fin del test")
        equity[-1] = acct.cash
    return BacktestResult(trades, pd.Series(equity, index=idx), initial_equity, rejected)
