# Despliegue (Fase 9) — solo PAPER

Arquitectura en producción:

- **Servidor (Hetzner u otro VPS):** Postgres + API (FastAPI) + worker 24/7 + Caddy (HTTPS).
  Todo con `docker compose`. Solo Caddy expone puertos (80/443); Postgres y la API quedan en
  una red interna. Contenedores sin root, con sistema de ficheros de solo lectura.
- **Vercel:** el dashboard (Next.js). No ejecuta el motor; solo lee la API con tokens de servidor.
- **Supabase:** solo el login del dashboard.
- **Sin claves de exchange:** en PAPER el worker usa datos públicos de Bitvavo. Las claves solo
  harán falta para LIVE, que exige tu autorización explícita (Fase 10).

## 1. Supabase (login del dashboard)
1. Crea un proyecto en supabase.com.
2. Authentication → Sign In / Providers: deja Email activado y **desactiva "Allow new users to sign up"**.
3. Authentication → Users → Add user: crea tu usuario con tu correo y una contraseña fuerte.
4. Project Settings → API: copia `Project URL` y la clave `anon` (las usarás en Vercel).

## 2. Servidor
1. Crea un servidor Ubuntu 24.04 (el más pequeño basta, 2 vCPU / 4 GB) con tu clave SSH.
   En el firewall del proveedor abre solo 22, 80 y 443.
2. Apunta un subdominio a la IP del servidor (registro DNS `A`), p. ej. `api.tudominio.com`.
3. En el servidor:
   ```bash
   curl -fsSL https://get.docker.com | sh
   git clone https://github.com/castrillolopezpablo-design/crypto-quant-system.git
   cd crypto-quant-system
   cp deploy/.env.example deploy/.env && chmod 600 deploy/.env
   ```
   (El repo es privado: usa una *deploy key* de solo lectura de GitHub.)
4. Genera los secretos (en tu PC o en el servidor):
   ```bash
   python3 -c "import secrets;print('POSTGRES_PASSWORD=' + secrets.token_urlsafe(32))"
   python3 -c "import secrets;print(secrets.token_urlsafe(32))"   # token de LECTURA
   python3 -c "import secrets;print(secrets.token_urlsafe(32))"   # token de ADMIN
   python3 -c "import hashlib,sys;print(hashlib.sha256(sys.argv[1].encode()).hexdigest())" TOKEN
   ```
   En `deploy/.env` van **solo los hashes** de los tokens. Los tokens en claro van a Vercel.
5. Arranca:
   ```bash
   docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
   docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps
   curl https://api.tudominio.com/health
   ```

## 3. Vercel (dashboard)
1. New Project → importa el repo → **Root Directory: `dashboard`**.
2. Variables de entorno (ninguna con `NEXT_PUBLIC_`):
   `CQS_API_URL=https://api.tudominio.com`, `CQS_READ_TOKEN`, `CQS_ADMIN_TOKEN`,
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `DASHBOARD_ALLOWED_EMAILS=tu@correo`.
3. Deploy. Entra con el usuario de Supabase.
4. En `deploy/.env` pon `CQS_CORS_ORIGIN=https://<tu-proyecto>.vercel.app` y reinicia la API.

## 4. Telegram (opcional)
Crea un bot con @BotFather, escribe al bot y obtén tu `chat_id`. Pon `TELEGRAM_BOT_TOKEN` y
`TELEGRAM_CHAT_ID` en `deploy/.env` y reinicia el worker.

## 5. Después del arranque
- El paper del servidor empieza con su propio estado. Cuando funcione, desactiva el workflow
  "Paper trading diario" de GitHub Actions para no tener dos carteras paralelas, o déjalo como
  respaldo sabiendo que son independientes.
- Copias de seguridad: `docker compose ... exec db pg_dump -U cqs cqs > backup.sql` (programa un cron).
- Actualizar: `git pull && docker compose ... up -d --build`.

## Operación
| Acción | Cómo |
|---|---|
| Parada de emergencia | Botón en el dashboard (escribe PARAR) |
| Reanudar tras revisar | Dashboard → Reanudar (escribe REANUDAR) |
| Ver logs | `docker compose -f deploy/docker-compose.yml logs -f worker` |
| Parar todo | `docker compose -f deploy/docker-compose.yml down` (los datos se conservan) |
