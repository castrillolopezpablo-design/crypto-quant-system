"""Persistencia del estado operativo (SQLAlchemy Core).

SQLite para paper trading en GitHub Actions y tests; PostgreSQL en el servidor con la misma URL
de SQLAlchemy (postgresql+psycopg://...). Todas las escrituras de un paso van en una transacción.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Column,
    Connection,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    insert,
    select,
    update,
)
from sqlalchemy.engine import Engine

metadata = MetaData()

account = Table(
    "account",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("mode", String(8), nullable=False),
    Column("cash", Float, nullable=False),
    Column("initial_equity", Float, nullable=False),
    Column("peak_equity", Float, nullable=False),
    Column("day_start_equity", Float, nullable=False),
    Column("day", String(10), nullable=False),
    Column("halts", Text, nullable=False, default="[]"),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)

positions = Table(
    "positions",
    metadata,
    Column("symbol", String(16), primary_key=True),
    Column("strategy", String(32), nullable=False),
    Column("qty", Float, nullable=False),
    Column("entry_price", Float, nullable=False),
    Column("entry_time", DateTime(timezone=True), nullable=False),
    Column("stop_price", Float, nullable=True),
    Column("fees", Float, nullable=False),
)

orders = Table(
    "orders",
    metadata,
    # client_order_id determinista = protección contra órdenes duplicadas tras reinicios
    Column("client_order_id", String(96), primary_key=True),
    Column("symbol", String(16), nullable=False),
    Column("side", String(4), nullable=False),
    Column("qty", Float, nullable=False),
    Column("price", Float, nullable=False),
    Column("fee", Float, nullable=False),
    Column("status", String(16), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

trades = Table(
    "trades",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("symbol", String(16), nullable=False),
    Column("strategy", String(32), nullable=False),
    Column("entry_time", DateTime(timezone=True), nullable=False),
    Column("exit_time", DateTime(timezone=True), nullable=False),
    Column("entry_price", Float, nullable=False),
    Column("exit_price", Float, nullable=False),
    Column("qty", Float, nullable=False),
    Column("fees", Float, nullable=False),
    Column("pnl", Float, nullable=False),
    Column("reason", String(64), nullable=False),
)

decisions = Table(
    "decisions",
    metadata,
    Column("decision_id", String(96), primary_key=True),
    Column("at", DateTime(timezone=True), nullable=False),
    Column("symbol", String(16), nullable=True),
    Column("action", String(32), nullable=False),
    Column("detail", Text, nullable=False),
)

equity_snapshots = Table(
    "equity_snapshots",
    metadata,
    Column("at", DateTime(timezone=True), primary_key=True),
    Column("equity", Float, nullable=False),
    Column("cash", Float, nullable=False),
    Column("exposure", Float, nullable=False),
    Column("drawdown_pct", Float, nullable=False),
)


def utcnow() -> datetime:
    return datetime.now(UTC)


class StateStore:
    def __init__(self, url: str) -> None:
        self.engine: Engine = create_engine(url, future=True)
        metadata.create_all(self.engine)

    @contextmanager
    def tx(self) -> Iterator[Connection]:
        with self.engine.begin() as conn:
            yield conn

    # --- cuenta -------------------------------------------------------------------------
    def init_account(self, conn: Connection, equity: float, day: str) -> None:
        if conn.execute(select(account.c.id)).first() is None:
            conn.execute(
                insert(account).values(
                    id=1,
                    mode="paper",
                    cash=equity,
                    initial_equity=equity,
                    peak_equity=equity,
                    day_start_equity=equity,
                    day=day,
                    halts="[]",
                    updated_at=utcnow(),
                )
            )

    def get_account(self, conn: Connection) -> dict[str, Any]:
        row = conn.execute(select(account)).mappings().one()
        d = dict(row)
        d["halts"] = set(json.loads(d["halts"]))
        return d

    def save_account(self, conn: Connection, **values: Any) -> None:
        if "halts" in values:
            values["halts"] = json.dumps(sorted(values["halts"]))
        values["updated_at"] = utcnow()
        conn.execute(update(account).where(account.c.id == 1).values(**values))

    # --- decisiones (idempotencia) -----------------------------------------------------
    def has_decision(self, conn: Connection, decision_id: str) -> bool:
        q = select(decisions.c.decision_id).where(decisions.c.decision_id == decision_id)
        return conn.execute(q).first() is not None

    def log_decision(
        self,
        conn: Connection,
        decision_id: str,
        action: str,
        detail: dict[str, Any] | str,
        symbol: str | None = None,
    ) -> None:
        text = detail if isinstance(detail, str) else json.dumps(detail, default=str)
        conn.execute(
            insert(decisions).values(
                decision_id=decision_id, at=utcnow(), symbol=symbol, action=action, detail=text
            )
        )

    # --- posiciones, órdenes, operaciones --------------------------------------------------
    def get_positions(self, conn: Connection) -> dict[str, dict[str, Any]]:
        return {r["symbol"]: dict(r) for r in conn.execute(select(positions)).mappings()}

    def has_order(self, conn: Connection, client_order_id: str) -> bool:
        q = select(orders.c.client_order_id).where(orders.c.client_order_id == client_order_id)
        return conn.execute(q).first() is not None
