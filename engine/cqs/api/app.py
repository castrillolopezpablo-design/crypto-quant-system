"""API de supervisión (FastAPI).

- Lectura: estado, posiciones, operaciones, equity, decisiones, configuración (sin secretos).
- Acciones: solo botón de emergencia y reanudación tras revisión. No hay ningún endpoint para
  cambiar límites de riesgo, pasar a LIVE, ampliar capital ni retirar fondos.
- Autenticación por token Bearer. En el servidor solo se guardan los SHA-256 de los tokens
  (CQS_READ_TOKEN_SHA256, CQS_ADMIN_TOKEN_SHA256). Sin tokens configurados todo se deniega.
"""

import hashlib
import hmac
import os
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select

from cqs.paper.trader import kill_switch, resume_halt
from cqs.persistence.store import StateStore, decisions, equity_snapshots, trades
from cqs.risk import RiskLimits
from cqs.strategies.trend_filter import TrendFilterParams

ALLOWED_RESUME = {"max_drawdown", "api_errors", "kill_switch"}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Settings(BaseModel):
    db_url: str
    limits_path: str
    read_token_sha256: str = ""
    admin_token_sha256: str = ""
    cors_origin: str = ""
    symbols: tuple[str, ...] = ("BTC/EUR", "ETH/EUR")

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            db_url=os.environ.get("CQS_DB_URL", "sqlite:///paper/state.db"),
            limits_path=os.environ.get("CQS_LIMITS", "config/risk_limits.yaml"),
            read_token_sha256=os.environ.get("CQS_READ_TOKEN_SHA256", ""),
            admin_token_sha256=os.environ.get("CQS_ADMIN_TOKEN_SHA256", ""),
            cors_origin=os.environ.get("CQS_CORS_ORIGIN", ""),
        )


class ActionBody(BaseModel):
    who: str = Field(min_length=2, max_length=64)


class ResumeBody(ActionBody):
    reason: str


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or Settings.from_env()
    store = StateStore(s.db_url)
    app = FastAPI(title="Crypto Quant System", version="0.7.0", docs_url=None, redoc_url=None)
    if s.cors_origin:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[s.cors_origin],
            allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type"],
        )

    def _role(authorization: str | None) -> str | None:
        if not authorization or not authorization.startswith("Bearer "):
            return None
        h = _hash(authorization.removeprefix("Bearer ").strip())
        if s.admin_token_sha256 and hmac.compare_digest(h, s.admin_token_sha256):
            return "admin"
        if s.read_token_sha256 and hmac.compare_digest(h, s.read_token_sha256):
            return "read"
        return None

    def reader(authorization: Annotated[str | None, Header()] = None) -> str:
        role = _role(authorization)
        if role is None:
            raise HTTPException(401, "no autorizado")
        return role

    def admin(authorization: Annotated[str | None, Header()] = None) -> str:
        if _role(authorization) != "admin":
            raise HTTPException(403, "se requiere permiso de administración")
        return "admin"

    @app.get("/health")
    def health() -> dict[str, Any]:
        with store.tx() as c:
            last = c.execute(
                select(equity_snapshots.c.at).order_by(equity_snapshots.c.at.desc())
            ).scalar()
        age = None
        if last is not None:
            last = last if last.tzinfo else last.replace(tzinfo=UTC)
            age = (datetime.now(UTC) - last).total_seconds() / 3600
        return {
            "ok": True,
            "last_step_hours_ago": None if age is None else round(age, 2),
            "stale": age is None or age > 26,
        }

    @app.get("/api/status")
    def status(_: Annotated[str, Depends(reader)]) -> dict[str, Any]:
        with store.tx() as c:
            try:
                acct = store.get_account(c)
            except Exception:  # noqa: BLE001 - cuenta aún no inicializada
                raise HTTPException(404, "sin estado todavía") from None
            pos = store.get_positions(c)
            last = (
                c.execute(select(equity_snapshots).order_by(equity_snapshots.c.at.desc()))
                .mappings()
                .first()
            )
        equity = last["equity"] if last else acct["cash"]
        return {
            "mode": acct["mode"],
            "equity": equity,
            "cash": acct["cash"],
            "initial_equity": acct["initial_equity"],
            "return_pct": (equity / acct["initial_equity"] - 1) * 100,
            "peak_equity": acct["peak_equity"],
            "drawdown_pct": last["drawdown_pct"] if last else 0.0,
            "exposure_pct": (last["exposure"] * 100) if last else 0.0,
            "halts": sorted(acct["halts"]),
            "open_positions": len(pos),
            "last_step": str(last["at"]) if last else None,
        }

    @app.get("/api/positions")
    def get_positions(_: Annotated[str, Depends(reader)]) -> list[dict[str, Any]]:
        with store.tx() as c:
            return list(store.get_positions(c).values())

    @app.get("/api/trades")
    def get_trades(
        _: Annotated[str, Depends(reader)], limit: Annotated[int, Query(le=1000)] = 200
    ) -> list[dict[str, Any]]:
        with store.tx() as c:
            q = select(trades).order_by(trades.c.exit_time.desc()).limit(limit)
            return [dict(r) for r in c.execute(q).mappings()]

    @app.get("/api/equity")
    def get_equity(_: Annotated[str, Depends(reader)]) -> list[dict[str, Any]]:
        with store.tx() as c:
            q = select(equity_snapshots).order_by(equity_snapshots.c.at)
            return [dict(r) for r in c.execute(q).mappings()]

    @app.get("/api/decisions")
    def get_decisions(
        _: Annotated[str, Depends(reader)], limit: Annotated[int, Query(le=1000)] = 100
    ) -> list[dict[str, Any]]:
        with store.tx() as c:
            q = select(decisions).order_by(decisions.c.at.desc()).limit(limit)
            return [dict(r) for r in c.execute(q).mappings()]

    @app.get("/api/config")
    def get_config(_: Annotated[str, Depends(reader)]) -> dict[str, Any]:
        limits = RiskLimits.from_yaml(s.limits_path)
        return {
            "exchange": "bitvavo",
            "symbols": list(s.symbols),
            "strategy": "trend_filter",
            "params": TrendFilterParams().as_dict(),
            "risk_limits": limits.model_dump(),
            "editable": False,  # los límites solo se cambian a mano en el servidor
        }

    @app.post("/api/kill")
    def kill_on(body: ActionBody, _: Annotated[str, Depends(admin)]) -> dict[str, Any]:
        kill_switch(store, True, who=body.who)
        return {"ok": True, "halts": status_halts()}

    @app.post("/api/kill/off")
    def kill_off(body: ActionBody, _: Annotated[str, Depends(admin)]) -> dict[str, Any]:
        kill_switch(store, False, who=body.who)
        return {"ok": True, "halts": status_halts()}

    @app.post("/api/resume")
    def resume(body: ResumeBody, _: Annotated[str, Depends(admin)]) -> dict[str, Any]:
        if body.reason not in ALLOWED_RESUME:
            raise HTTPException(422, f"motivo no válido: {sorted(ALLOWED_RESUME)}")
        resume_halt(store, body.reason, who=body.who)
        return {"ok": True, "halts": status_halts()}

    def status_halts() -> list[str]:
        with store.tx() as c:
            return sorted(store.get_account(c)["halts"])

    return app


def hash_token(token: str) -> str:
    """Utilidad para generar el hash que se guarda en el servidor."""
    return _hash(token)
