"""Exporta el estado de una cartera paper a JSON, con el mismo formato que la API.

Sirve para el modo sin servidor: el workflow diario guarda el JSON en la rama `paper` y la
app lo lee desde GitHub. Se genera llamando a la propia API en proceso, así el formato no
puede divergir.

python -m cqs.paper.snapshot --db sqlite:///paper/state.db --limits config/risk_limits.yaml \
    --name principal --out snapshot.json
"""

from __future__ import annotations

import argparse
import json
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from cqs.api.app import Settings, create_app, hash_token


def build_snapshot(
    db_url: str, limits_path: str, name: str, symbols: tuple[str, ...]
) -> dict[str, Any]:
    token = secrets.token_urlsafe(16)
    app = create_app(
        Settings(
            db_url=db_url,
            limits_path=limits_path,
            read_token_sha256=hash_token(token),
            admin_token_sha256="",  # nunca hay acciones desde aquí
            symbols=symbols,
        )
    )
    h = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as c:
        st = c.get("/api/status", headers=h)
        snap: dict[str, Any] = {
            "name": name,
            "generated_at": datetime.now(UTC).isoformat(),
            "status": st.json() if st.status_code == 200 else None,
            "positions": c.get("/api/positions", headers=h).json(),
            "trades": c.get("/api/trades?limit=1000", headers=h).json(),
            "equity": c.get("/api/equity", headers=h).json(),
            "decisions": c.get("/api/decisions?limit=300", headers=h).json(),
            "config": c.get("/api/config", headers=h).json(),
        }
    return snap


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cqs-snapshot")
    ap.add_argument("--db", required=True)
    ap.add_argument("--limits", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--symbols", default="BTC/EUR,ETH/EUR")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    syms = tuple(x.strip() for x in a.symbols.split(",") if x.strip())
    snap = build_snapshot(a.db, a.limits, a.name, syms)
    Path(a.out).write_text(json.dumps(snap, default=str, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
