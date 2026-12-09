// Lógica pura del modo sin servidor (sin dependencias de Next), probada con node --test.
export const PORTFOLIOS = ["principal", "doge"] as const;
export type Portfolio = (typeof PORTFOLIOS)[number];

export const PORTFOLIO_LABEL: Record<Portfolio, string> = {
  principal: "BTC/ETH",
  doge: "DOGE (experimento)",
};

export function asPortfolio(v: string | undefined | null): Portfolio {
  return (PORTFOLIOS as readonly string[]).includes(v ?? "") ? (v as Portfolio) : "principal";
}

const GH = "https://api.github.com";

export function snapshotUrl(repo: string, p: Portfolio, api = GH): string {
  if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) throw new Error("CQS_GITHUB_REPO no válido");
  return `${api}/repos/${repo}/contents/snapshot-${p}.json?ref=paper`;
}

export function dispatchUrl(repo: string, api = GH): string {
  if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) throw new Error("CQS_GITHUB_REPO no válido");
  return `${api}/repos/${repo}/actions/workflows/control.yml/dispatches`;
}

export type ControlAction = "kill" | "kill_off" | "resume";

// Entradas del workflow de control. La parada de emergencia se aplica a todas las carteras.
export function controlInputs(
  action: ControlAction,
  p: Portfolio,
  reason = "",
): Record<string, string> {
  if (action === "resume" && !["max_drawdown", "api_errors"].includes(reason)) {
    throw new Error("motivo no válido");
  }
  return {
    portfolio: action === "kill" ? "todas" : p,
    action,
    reason: action === "resume" ? reason : "",
    who: "app",
  };
}

function parseUtc(s: string): number {
  return Date.parse(/Z$|[+-]\d\d:\d\d$/.test(s) ? s : `${s.replace(" ", "T")}Z`);
}

export function hoursSince(lastStep: string | null | undefined, now = Date.now()): number | null {
  if (!lastStep) return null;
  const t = parseUtc(lastStep);
  return Number.isNaN(t) ? null : (now - t) / 3_600_000;
}

export function isStale(lastStep: string | null | undefined, now = Date.now()): boolean {
  const h = hoursSince(lastStep, now);
  return h === null || h > 26;
}
