"""Genera deploy/.env con secretos aleatorios. Uso: python3 deploy/gen-secrets.py
Después rellena a mano APP_DOMAIN, SUPABASE_URL, SUPABASE_ANON_KEY y DASHBOARD_ALLOWED_EMAILS.
"""

import hashlib
import os
import secrets
import sys
from pathlib import Path

out = Path(__file__).with_name(".env")
if out.exists():
    sys.exit(f"{out} ya existe: no lo sobrescribo.")
read, admin = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
h = lambda t: hashlib.sha256(t.encode()).hexdigest()  # noqa: E731
out.write_text(
    f"""# Generado por gen-secrets.py. NO lo subas al repositorio.
POSTGRES_PASSWORD={secrets.token_urlsafe(32)}
CQS_READ_TOKEN={read}
CQS_ADMIN_TOKEN={admin}
CQS_READ_TOKEN_SHA256={h(read)}
CQS_ADMIN_TOKEN_SHA256={h(admin)}
APP_DOMAIN=bot.tudominio.com
SUPABASE_URL=
SUPABASE_ANON_KEY=
DASHBOARD_ALLOWED_EMAILS=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
"""
)
os.chmod(out, 0o600)
print(f"Creado {out} (permisos 600). Rellena los campos vacíos.")
