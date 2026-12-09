# Despliegue (Fase 9) — solo PAPER

Hay dos formas. **La A no necesita servidor** y es la recomendada para empezar.

## A. Sin servidor: bot en GitHub Actions y app en Vercel (gratis)
- El bot ya se ejecuta cada noche en GitHub Actions (workflow "Paper trading diario"). Tras cada
  paso deja el estado de cada cartera en la rama `paper` (`snapshot-principal.json`,
  `snapshot-doge.json`).
- La app (Vercel, plan gratuito) lee ese estado con un token de GitHub de solo lectura y, para la
  parada de emergencia, lanza el workflow "Control (parada de emergencia)". La parada se aplica
  en 1–2 minutos y siempre antes del siguiente paso diario.
- El motor NO corre en Vercel: Vercel solo muestra la app.

Pasos:
1. **Supabase:** igual que en el apartado 1 de abajo.
2. **Token de GitHub:** github.com → Settings → Developer settings → Fine-grained tokens →
   Generate. Repository access: *Only select repositories* → `crypto-quant-system`.
   Permisos: **Contents: Read-only** y **Actions: Read and write**. Nada más. Caducidad: 1 año.
3. **Vercel:** New Project → importa el repo → Root Directory `dashboard`. Variables:
   `CQS_SOURCE=github`, `CQS_GITHUB_REPO=castrillolopezpablo-design/crypto-quant-system`,
   `CQS_GITHUB_TOKEN=<token>`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
   `DASHBOARD_ALLOWED_EMAILS=<tu correo>`. Deploy.
4. Abre la dirección `https://<proyecto>.vercel.app` en el móvil e instálala (apartado 3).

## B. Con servidor propio (todo en un VPS)

Arquitectura en producción:

- **Un solo servidor (Hetzner u otro VPS), un solo comando:** el bot (Postgres + API + worker
  24/7) y la **app del panel**, detrás de Caddy con HTTPS. Solo Caddy expone puertos (80/443).
  La API del motor no sale a internet: la app la consulta por la red interna de Docker.
  Contenedores sin root, con sistema de ficheros de solo lectura.
- **La app se instala en el móvil o el PC** desde el navegador (es una PWA: icono propio y
  pantalla completa, sin tiendas de apps).
- **Supabase:** solo el login de la app.
- **Vercel (opcional):** si prefieres el panel fuera del servidor (ver el final).
- **Sin claves de exchange:** en PAPER el worker usa datos públicos de Bitvavo. Las claves solo
  harán falta para LIVE, que exige tu autorización explícita (Fase 10).

## 1. Supabase (login del dashboard)
1. Crea un proyecto en supabase.com.
2. Authentication → Sign In / Providers: deja Email activado y **desactiva "Allow new users to sign up"**.
3. Authentication → Users → Add user: crea tu usuario con tu correo y una contraseña fuerte.
4. Project Settings → API: copia `Project URL` y la clave `anon`.

## 2. Servidor
1. Crea un servidor Ubuntu 24.04 (el más pequeño basta, 2 vCPU / 4 GB) con tu clave SSH.
   En el firewall del proveedor abre solo 22, 80 y 443.
2. Apunta un subdominio a la IP del servidor (registro DNS `A`), p. ej. `bot.tudominio.com`.
3. En el servidor:
   ```bash
   curl -fsSL https://get.docker.com | sh
   git clone https://github.com/castrillolopezpablo-design/crypto-quant-system.git
   cd crypto-quant-system
   python3 deploy/gen-secrets.py     # crea deploy/.env con contraseñas y tokens aleatorios
   nano deploy/.env                  # rellena APP_DOMAIN, SUPABASE_URL, SUPABASE_ANON_KEY y tu correo
   ```
   (El repo es privado: usa una *deploy key* de solo lectura de GitHub.)
4. Arranca todo (bot + app):
   ```bash
   docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
   docker compose -f deploy/docker-compose.yml --env-file deploy/.env ps
   ```
5. Abre `https://bot.tudominio.com` y entra con tu usuario de Supabase.

## 3. Instalar la app en el móvil
- **iPhone (Safari):** abre la dirección → botón Compartir → "Añadir a pantalla de inicio".
- **Android (Chrome):** abre la dirección → menú ⋮ → "Instalar aplicación".
- **PC (Chrome/Edge):** icono de instalar en la barra de direcciones.

La app muestra capital, drawdown, posiciones, operaciones y decisiones, y tiene el botón de
parada de emergencia. No puede cambiar límites, pasar a LIVE ni retirar fondos.

## 4. Telegram (opcional)
Crea un bot con @BotFather, escribe al bot y obtén tu `chat_id`. Pon `TELEGRAM_BOT_TOKEN` y
`TELEGRAM_CHAT_ID` en `deploy/.env` y reinicia el worker.

## 5. Después del arranque
- El paper del servidor empieza con su propio estado. Cuando funcione, desactiva el workflow
  "Paper trading diario" de GitHub Actions para no tener dos carteras paralelas, o déjalo como
  respaldo sabiendo que son independientes.
- Copias de seguridad: `docker compose ... exec db pg_dump -U cqs cqs > backup.sql` (programa un cron).
- Actualizar: `git pull && docker compose ... up -d --build`.

## Alternativa: panel en Vercel
1. New Project → importa el repo → **Root Directory: `dashboard`**.
2. Variables de entorno (ninguna con `NEXT_PUBLIC_`):
   `CQS_API_URL=https://api.tudominio.com`, `CQS_READ_TOKEN`, `CQS_ADMIN_TOKEN`,
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `DASHBOARD_ALLOWED_EMAILS=tu@correo`.
3. Deploy. Entra con el usuario de Supabase.
4. En `deploy/.env` activa `CADDYFILE=./Caddyfile.vercel`, `API_DOMAIN=api.tudominio.com` y
   `CQS_CORS_ORIGIN=https://<tu-proyecto>.vercel.app`, y reinicia. En este modo la API sí se
   publica en `API_DOMAIN` (protegida por tokens).

## Operación
| Acción | Cómo |
|---|---|
| Parada de emergencia | Botón en la app (escribe PARAR) |
| Reanudar tras revisar | App → Reanudar (escribe REANUDAR) |
| Ver logs | `docker compose -f deploy/docker-compose.yml logs -f worker` |
| Parar todo | `docker compose -f deploy/docker-compose.yml down` (los datos se conservan) |
