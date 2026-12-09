import "server-only";
import { cookies } from "next/headers";
import {
  asPortfolio,
  controlInputs,
  dispatchUrl,
  hoursSince,
  isStale,
  snapshotUrl,
  type ControlAction,
  type Portfolio,
} from "./github-core";
import type { Config, Decision, EquityPoint, Health, Position, Status, Trade } from "./types";

// Todo se ejecuta en el servidor: ningún token llega al navegador.
// Dos modos:
//  - "server" (por defecto): la app consulta la API del motor (CQS_API_URL).
//  - "github": sin servidor. Lee el estado que el workflow diario deja en la rama `paper` y
//    lanza el workflow de control para la parada de emergencia (CQS_GITHUB_TOKEN, de servidor).

export type Result<T> = { ok: true; data: T } | { ok: false; error: string };

export const isGithubMode = () => process.env.CQS_SOURCE === "github";

export async function currentPortfolio(): Promise<Portfolio> {
  if (!isGithubMode()) return "principal";
  return asPortfolio((await cookies()).get("cqs_portfolio")?.value);
}

// ---------- modo servidor ----------
function base(): string {
  const url = process.env.CQS_API_URL;
  if (!url) throw new Error("CQS_API_URL no configurada");
  return url.replace(/\/$/, "");
}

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

// ---------- modo GitHub ----------
type Snapshot = {
  name: string;
  generated_at: string;
  status: Status | null;
  positions: Position[];
  trades: Trade[];
  equity: EquityPoint[];
  decisions: Decision[];
  config: Config;
};

// Solo para pruebas locales; en producción siempre api.github.com.
const ghApi = () => process.env.CQS_GITHUB_API_TEST_URL || undefined;

function ghHeaders(accept: string): Record<string, string> {
  return {
    Authorization: `Bearer ${process.env.CQS_GITHUB_TOKEN ?? ""}`,
    Accept: accept,
    "X-GitHub-Api-Version": "2022-11-28",
  };
}

async function snapshot(): Promise<Result<Snapshot>> {
  try {
    const repo = process.env.CQS_GITHUB_REPO ?? "";
    const r = await fetch(snapshotUrl(repo, await currentPortfolio(), ghApi()), {
      headers: ghHeaders("application/vnd.github.raw+json"),
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (r.status === 404) return { ok: false, error: "sin estado todavía (espera al paso diario)" };
    if (!r.ok) return { ok: false, error: `GitHub HTTP ${r.status}` };
    return { ok: true, data: (await r.json()) as Snapshot };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "error desconocido" };
  }
}

function pick<T>(f: (s: Snapshot) => T | null): () => Promise<Result<T>> {
  return async () => {
    const s = await snapshot();
    if (!s.ok) return s;
    const v = f(s.data);
    return v === null ? { ok: false, error: "sin estado todavía" } : { ok: true, data: v };
  };
}

const githubApi = {
  health: pick<Health>((s) => {
    const last = s.status?.last_step ?? null;
    const h = hoursSince(last);
    return { ok: true, last_step_hours_ago: h === null ? null : Math.round(h * 100) / 100, stale: isStale(last) };
  }),
  status: pick((s) => s.status),
  positions: pick((s) => s.positions),
  trades: (limit = 200) => pick((s) => s.trades.slice(0, limit))(),
  equity: pick((s) => s.equity),
  decisions: (limit = 100) => pick((s) => s.decisions.slice(0, limit))(),
  config: pick((s) => s.config),
};

const serverApi = {
  health: () => get<Health>("/health", false),
  status: () => get<Status>("/api/status"),
  positions: () => get<Position[]>("/api/positions"),
  trades: (limit = 200) => get<Trade[]>(`/api/trades?limit=${limit}`),
  equity: () => get<EquityPoint[]>("/api/equity"),
  decisions: (limit = 100) => get<Decision[]>(`/api/decisions?limit=${limit}`),
  config: () => get<Config>("/api/config"),
};

export const api = {
  health: () => (isGithubMode() ? githubApi.health() : serverApi.health()),
  status: () => (isGithubMode() ? githubApi.status() : serverApi.status()),
  positions: () => (isGithubMode() ? githubApi.positions() : serverApi.positions()),
  trades: (limit = 200) => (isGithubMode() ? githubApi.trades(limit) : serverApi.trades(limit)),
  equity: () => (isGithubMode() ? githubApi.equity() : serverApi.equity()),
  decisions: (limit = 100) =>
    isGithubMode() ? githubApi.decisions(limit) : serverApi.decisions(limit),
  config: () => (isGithubMode() ? githubApi.config() : serverApi.config()),
};

// ---------- acciones (parada de emergencia y reanudación) ----------
export type AdminResult = { ok: true; queued: boolean } | { ok: false; error: string };

async function serverAdmin(path: string, body: Record<string, string>): Promise<AdminResult> {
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
    return r.ok ? { ok: true, queued: false } : { ok: false, error: `HTTP ${r.status}` };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "error desconocido" };
  }
}

async function githubAdmin(action: ControlAction, reason?: string): Promise<AdminResult> {
  if (!process.env.CQS_GITHUB_TOKEN) return { ok: false, error: "CQS_GITHUB_TOKEN no configurado" };
  try {
    const inputs = controlInputs(action, await currentPortfolio(), reason);
    const r = await fetch(dispatchUrl(process.env.CQS_GITHUB_REPO ?? "", ghApi()), {
      method: "POST",
      headers: { ...ghHeaders("application/vnd.github+json"), "Content-Type": "application/json" },
      body: JSON.stringify({ ref: "main", inputs }),
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    return r.status === 204 ? { ok: true, queued: true } : { ok: false, error: `GitHub HTTP ${r.status}` };
  } catch (e) {
    return { ok: false, error: e instanceof Error ? e.message : "error desconocido" };
  }
}

export async function adminAction(action: ControlAction, reason?: string): Promise<AdminResult> {
  if (isGithubMode()) return githubAdmin(action, reason);
  if (action === "kill") return serverAdmin("/api/kill", { who: "dashboard" });
  if (action === "kill_off") return serverAdmin("/api/kill/off", { who: "dashboard" });
  return serverAdmin("/api/resume", { reason: reason ?? "", who: "dashboard" });
}
