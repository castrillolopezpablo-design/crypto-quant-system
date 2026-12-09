# Dashboard (Next.js + TypeScript + Tailwind)

Panel privado de supervisión. Solo lee el estado del motor y ofrece el botón de emergencia.
No puede cambiar límites de riesgo, pasar a LIVE, ampliar capital ni retirar fondos: la API no
tiene endpoints para eso.

## Seguridad
- Los tokens de la API viven solo en el servidor (Server Components y Server Actions). Ninguna
  variable usa `NEXT_PUBLIC_`; el CI lo comprueba.
- Acceso con Supabase Auth (correo y contraseña), gestionado solo en servidor. Además, una lista
  blanca de correos (`DASHBOARD_ALLOWED_EMAILS`): aunque alguien tenga cuenta en Supabase, si no
  está en la lista no entra. Desactiva los registros públicos en Supabase y crea tu usuario a mano.
- Cada Server Action vuelve a comprobar la sesión. El botón de emergencia pide escribir `PARAR`
  y la reanudación `REANUDAR`; ambas quedan registradas en el motor.
- Cabeceras: `X-Frame-Options: DENY`, HSTS, `nosniff`, `no-referrer`; `noindex`.

## Variables (Vercel → Settings → Environment Variables)
Ver `.env.example`: `CQS_API_URL`, `CQS_READ_TOKEN`, `CQS_ADMIN_TOKEN`, `SUPABASE_URL`,
`SUPABASE_ANON_KEY`, `DASHBOARD_ALLOWED_EMAILS`.

## Desarrollo
```bash
npm install
npm test          # tests de la lista blanca
npm run build
```
El motor de ejecución **no** se aloja en Vercel: corre en el servidor (Fase 9).
