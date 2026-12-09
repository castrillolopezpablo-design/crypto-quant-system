import "server-only";
import type { Config, Decision, EquityPoint, Health, Position, Status, Trade } from "./types";

// Solo se ejecuta en el servidor: el token nunca llega al navegador.
function base(): string {
  const url = process.env.CQS_API_URL;
  if (!url) throw new Error("CQS_API_URL no configurada");
  return url.replace(/\/$/, "");
}

export type Result<T> = { ok: true; data: T } | { ok: false; error: string };

async function get<T>(path: string, auth = true): Promise<Result<T>> {
  try {
    const headers: Record<string, string> = {};
    if (auth) headers.Authorization = `Bearer ${process.env.CQS_READ_TOKEN ?? ""}`;
    const r = await fetch(`${base()}${path}`, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (!r.ok) return { ok: false, error: `HTTP ${r.status}` };
    return { ok: true, data: (await r.json()) as T };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "error desconocido" };
  }
}

export const api = {
  health: () => get<Health>("/health", false),
  status: () => get<Status>("/api/status"),
  positions: () => get<Position[]>("/api/positions"),
  trades: (limit = 200) => get<Trade[]>(`/api/trades?limit=${limit}`),
  equity: () => get<EquityPoint[]>("/api/equity"),
  decisions: (limit = 100) => get<Decision[]>(`/api/decisions?limit=${limit}`),
  config: () => get<Config>("/api/config"),
};

export async function adminPost(
  path: "/api/kill" | "/api/kill/off" | "/api/resume",
  body: Record<string, string>,
): Promise<Result<{ halts: string[] }>> {
  const token = process.env.CQS_ADMIN_TOKEN;
  if (!token) return { ok: false, error: "CQS_ADMIN_TOKEN no configurado" };
  try {
    const r = await fetch(`${base()}${path}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (!r.ok) return { ok: false, error: `HTTP ${r.status}` };
    return { ok: true, data: (await r.json()) as { halts: string[] } };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "error desconocido" };
  }
}
