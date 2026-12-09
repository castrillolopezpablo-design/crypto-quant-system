"""Paper trading del filtro de tendencia diario.

Un `step()` por ejecución (diaria, tras el cierre UTC). Es idempotente: repetirlo para el mismo día
no duplica decisiones ni órdenes, así que es seguro tras un reinicio o un reintento.

Orden de cada paso:
1. Cargar estado persistido y comprobar paradas (kill switch, drawdown).
2. Validar datos: series completas, coherentes y no desactualizadas. Si no, no se opera.
3. Comprobar stops de catástrofe con el mínimo de la última vela.
4. Para cada par, decidir con la última vela diaria cerrada y ejecutar en simulación al precio
   actual (ask para comprar, bid para vender) con comisión y slippage.
5. Actualizar equity, pico y drawdown; registrar instantánea; alertar.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import pandas as pd
from sqlalchemy import delete, insert

from cqs.backtest.costs import BITVAVO, CostModel
from cqs.core.timeframes import Timeframe, to_utc
from cqs.data.validation import staleness_bars, validate_ohlcv
from cqs.notify import LogNotifier, Notifier
from cqs.persistence.store import (
    StateStore,
    equity_snapshots,
    orders,
    positions,
    trades,
    utcnow,
)
from cqs.risk import RiskLimits
from cqs.strategies.trend_filter import TrendFilterParams, trend_filter_signals

log = logging.getLogger("cqs.paper")
STRATEGY = "trend_filter"


@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2

    @property
    def spread_pct(self) -> float:
        return (self.ask - self.bid) / self.mid * 100


@dataclass
class StepReport:
    day: str
    equity: float
    drawdown_pct: float
    actions: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    halted: bool = False


class PaperTrader:
    def __init__(
        self,
        store: StateStore,
        limits: RiskLimits,
        params: TrendFilterParams | None = None,
        costs: CostModel = BITVAVO,
        notifier: Notifier | None = None,
        initial_equity: float = 500.0,
    ) -> None:
        self.store = store
        self.limits = limits
        self.params = params or TrendFilterParams()
        self.costs = costs
        self.notify = notifier or LogNotifier()
        self.initial_equity = initial_equity

    # ------------------------------------------------------------------------------------
    def step(
        self, now: pd.Timestamp, dailies: dict[str, pd.DataFrame], quotes: dict[str, Quote]
    ) -> StepReport:
        now = to_utc(now)
        day = str(now.date())
        with self.store.tx() as conn:
            self.store.init_account(conn, self.initial_equity, day)
            acct = self.store.get_account(conn)
            pos = self.store.get_positions(conn)
            if acct["mode"] != "paper":
                raise RuntimeError("este motor solo opera en PAPER")
            if acct["day"] != day:  # nuevo día UTC: se reinicia la referencia de pérdida diaria
                acct["day_start_equity"] = self._equity(acct["cash"], pos, quotes)
                acct["halts"].discard("daily_loss")
                acct["day"] = day
            report = StepReport(day, 0.0, 0.0)

            if "kill_switch" in acct["halts"] or "max_drawdown" in acct["halts"]:
                report.halted = True
                report.skipped.append("operativa detenida: " + ", ".join(sorted(acct["halts"])))

            # 2) validación de datos por par
            valid: dict[str, pd.DataFrame] = {}
            for sym, df in dailies.items():
                problem = self._data_problem(df, now, quotes.get(sym))
                if problem:
                    report.skipped.append(f"{sym}: {problem}")
                    did = f"skip:{sym}:{day}"
                    if not self.store.has_decision(conn, did):
                        self.store.log_decision(conn, did, "skip", problem, sym)
                        self.notify.send(f"⚠️ {sym}: no se opera hoy ({problem})")
                else:
                    valid[sym] = df

            # 3) stops de catástrofe (el exchange los tendría como órdenes reales)
            # Se comprueban aunque los datos no pasen la validación: en real son órdenes en el
            # exchange y se ejecutan sin depender del bot.
            for sym, p in list(pos.items()):
                df_s = dailies.get(sym)
                entered = to_utc(pd.Timestamp(p["entry_time"])).normalize()
                if (
                    df_s is not None
                    and not df_s.empty
                    and p["stop_price"]
                    and df_s.index[-1] >= entered  # solo velas posteriores a la entrada
                ):
                    last = df_s.iloc[-1]
                    if last["low"] <= p["stop_price"]:
                        ref = min(float(last["open"]), float(p["stop_price"]))
                        self._sell(
                            conn,
                            sym,
                            p,
                            ref,
                            f"stop-{sym}-{valid[sym].index[-1].date()}",
                            "stop catástrofe",
                            now,
                        )
                        report.actions.append(f"{sym}: stop de catástrofe a {ref:.2f}")
                        pos.pop(sym)
                        acct["cash"] = self.store.get_account(conn)["cash"]

            # 4) decisiones con la última vela diaria cerrada
            equity = self._equity(acct["cash"], pos, quotes)
            per_asset = self.limits.trend_filter_allocation_pct / 100 / max(1, len(dailies))
            for sym, df in valid.items():
                bar_day = df.index[-1].date()
                did = f"tf:{sym}:{bar_day}"
                if self.store.has_decision(conn, did):
                    continue  # ya decidido para esta vela (reinicio o reintento)
                sig = trend_filter_signals(df, self.params).iloc[-1]
                q = quotes[sym]
                detail: dict[str, Any] = {
                    "close": float(df["close"].iloc[-1]),
                    "sma": float(sig["sma"]),
                    "state": int(sig["state"]),
                    "weight": float(sig["weight"]),
                }
                if sym in pos and sig["state"] == 0:
                    self._sell(conn, sym, pos[sym], q.bid, f"{did}:sell", "señal", now)
                    pos.pop(sym)
                    report.actions.append(f"{sym}: venta por señal a {q.bid:.2f}")
                    self.store.log_decision(conn, did, "sell", detail, sym)
                elif sym not in pos and sig["state"] == 1 and not report.halted:
                    acct_now = self.store.get_account(conn)
                    target = equity * float(sig["weight"]) * per_asset
                    reason = self._buy_block_reason(acct_now, target, q)
                    if reason:
                        self.store.log_decision(
                            conn, did, "rechazada", {**detail, "motivo": reason}, sym
                        )
                        report.skipped.append(f"{sym}: compra rechazada ({reason})")
                        continue
                    stop = float(sig["catastrophe_stop"])
                    self._buy(conn, sym, target, q.ask, stop, f"{did}:buy", now)
                    pos = self.store.get_positions(conn)
                    report.actions.append(f"{sym}: compra de {target:.2f} € a {q.ask:.2f}")
                    self.store.log_decision(conn, did, "buy", {**detail, "notional": target}, sym)
                else:
                    self.store.log_decision(conn, did, "mantener", detail, sym)

            # 5) equity, drawdown y paradas
            acct = {
                **self.store.get_account(conn),
                "day": acct["day"],
                "day_start_equity": acct["day_start_equity"],
                "halts": acct["halts"],
            }
            pos = self.store.get_positions(conn)
            equity = self._equity(acct["cash"], pos, quotes)
            peak = max(acct["peak_equity"], equity)
            dd = (1 - equity / peak) * 100
            if dd >= self.limits.max_drawdown_pct and "max_drawdown" not in acct["halts"]:
                acct["halts"].add("max_drawdown")
                report.halted = True
                self.notify.send(
                    f"🛑 Drawdown {dd:.1f} % ≥ {self.limits.max_drawdown_pct} %: "
                    "operativa detenida. Requiere revisión humana para reanudar."
                )
            daily = (equity / acct["day_start_equity"] - 1) * 100
            if daily <= -self.limits.max_daily_loss_pct:
                acct["halts"].add("daily_loss")
            self.store.save_account(
                conn,
                peak_equity=peak,
                halts=acct["halts"],
                day=acct["day"],
                day_start_equity=acct["day_start_equity"],
            )
            exposure = sum(p["qty"] * quotes[s].mid for s, p in pos.items() if s in quotes)
            conn.execute(
                delete(equity_snapshots).where(equity_snapshots.c.at == now.to_pydatetime())
            )
            conn.execute(
                insert(equity_snapshots).values(
                    at=now.to_pydatetime(),
                    equity=equity,
                    cash=acct["cash"],
                    exposure=exposure / equity if equity else 0.0,
                    drawdown_pct=dd,
                )
            )
            report.equity, report.drawdown_pct = equity, dd
            for a in report.actions:
                self.notify.send(f"📈 PAPER {a}")
            return report

    # ------------------------------------------------------------------------------------
    def _data_problem(self, df: pd.DataFrame, now: pd.Timestamp, q: Quote | None) -> str:
        if df.empty or len(df) < self.params.sma_n + 1:
            return "historia insuficiente"
        rep = validate_ohlcv(df, Timeframe.D1)
        if not rep.ok:
            return "datos inválidos: " + "; ".join(rep.hard_errors)
        tail = df.iloc[-(self.params.sma_n + 1) :]
        if (tail.index[1:] - tail.index[:-1]).max() > Timeframe.D1.delta:
            return "huecos en las velas recientes"
        lag = staleness_bars(df.index[-1], now, Timeframe.D1)
        if lag > self.limits.max_data_lag_bars - 1:
            return f"datos desactualizados ({lag} velas de retraso)"
        if q is None or q.bid <= 0 or q.ask < q.bid:
            return "cotización inválida"
        if q.spread_pct > self.limits.max_spread_pct:
            return f"spread {q.spread_pct:.3f} % demasiado alto"
        if abs(q.mid / float(df["close"].iloc[-1]) - 1) > 0.15:
            return "precio actual incoherente con la última vela (>15 %)"
        return ""

    def _buy_block_reason(self, acct: dict[str, Any], notional: float, q: Quote) -> str:
        if acct["halts"]:
            return "paradas activas: " + ", ".join(sorted(acct["halts"]))
        if notional < self.costs.min_order_quote:
            return f"tamaño {notional:.2f} € menor que el mínimo {self.costs.min_order_quote} €"
        if notional * (1 + self.costs.taker_fee_pct / 100) > acct["cash"]:
            return "efectivo insuficiente (sin apalancamiento)"
        return ""

    def _equity(
        self, cash: float, pos: dict[str, dict[str, Any]], quotes: dict[str, Quote]
    ) -> float:
        val = 0.0
        for s, p in pos.items():
            px = quotes[s].bid if s in quotes else p["entry_price"]
            val += p["qty"] * px
        return cash + val

    def _buy(
        self,
        conn: Any,
        sym: str,
        notional: float,
        ask: float,
        stop: float,
        coid: str,
        now: pd.Timestamp,
    ) -> None:
        if self.store.has_order(conn, coid):
            return
        price = ask * (1 + self.costs.slippage_pct / 100)
        qty = notional / price
        fee = self.costs.fee(notional)
        conn.execute(
            insert(orders).values(
                client_order_id=coid,
                symbol=sym,
                side="buy",
                qty=qty,
                price=price,
                fee=fee,
                status="filled",
                created_at=utcnow(),
            )
        )
        conn.execute(
            insert(positions).values(
                symbol=sym,
                strategy=STRATEGY,
                qty=qty,
                entry_price=price,
                entry_time=now.to_pydatetime(),
                stop_price=stop,
                fees=fee,
            )
        )
        cash = self.store.get_account(conn)["cash"] - notional - fee
        self.store.save_account(conn, cash=cash)

    def _sell(
        self,
        conn: Any,
        sym: str,
        p: dict[str, Any],
        bid: float,
        coid: str,
        reason: str,
        now: pd.Timestamp,
    ) -> None:
        if self.store.has_order(conn, coid):
            return
        price = bid * (1 - self.costs.slippage_pct / 100)
        notional = p["qty"] * price
        fee = self.costs.fee(notional)
        conn.execute(
            insert(orders).values(
                client_order_id=coid,
                symbol=sym,
                side="sell",
                qty=p["qty"],
                price=price,
                fee=fee,
                status="filled",
                created_at=utcnow(),
            )
        )
        pnl = p["qty"] * (price - p["entry_price"]) - p["fees"] - fee
        conn.execute(
            insert(trades).values(
                symbol=sym,
                strategy=p["strategy"],
                entry_time=p["entry_time"],
                exit_time=now.to_pydatetime(),
                entry_price=p["entry_price"],
                exit_price=price,
                qty=p["qty"],
                fees=p["fees"] + fee,
                pnl=pnl,
                reason=reason,
            )
        )
        conn.execute(delete(positions).where(positions.c.symbol == sym))
        cash = self.store.get_account(conn)["cash"] + notional - fee
        self.store.save_account(conn, cash=cash)
        self.notify.send(f"PAPER cierre {sym}: resultado neto {pnl:+.2f} € ({reason})")


def kill_switch(store: StateStore, on: bool, who: str) -> None:
    """Botón de emergencia: detiene nuevas operaciones. Reanudar exige identificar a la persona."""
    if not who.strip():
        raise PermissionError("hay que identificar a la persona que actúa")
    with store.tx() as conn:
        acct = store.get_account(conn)
        halts = set(acct["halts"])
        if on:
            halts.add("kill_switch")
        else:
            halts.discard("kill_switch")
        store.save_account(conn, halts=halts)
        store.log_decision(
            conn,
            f"kill:{utcnow().isoformat()}",
            "kill_switch_on" if on else "kill_switch_off",
            {"by": who},
        )


def resume_halt(store: StateStore, reason: str, who: str) -> None:
    """Levanta una parada crítica (p. ej. max_drawdown) tras revisión humana."""
    if not who.strip():
        raise PermissionError("reanudar requiere identificar a la persona que lo autoriza")
    with store.tx() as conn:
        acct = store.get_account(conn)
        halts = set(acct["halts"])
        halts.discard(reason)
        values: dict[str, Any] = {"halts": halts}
        if reason == "max_drawdown":
            pos = store.get_positions(conn)
            values["peak_equity"] = acct["cash"] + sum(
                p["qty"] * p["entry_price"] for p in pos.values()
            )
        store.save_account(conn, **values)
        store.log_decision(
            conn, f"resume:{reason}:{utcnow().isoformat()}", "resume", {"by": who, "reason": reason}
        )
