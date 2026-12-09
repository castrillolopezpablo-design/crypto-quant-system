export type Status = {
  mode: string;
  equity: number;
  cash: number;
  initial_equity: number;
  return_pct: number;
  peak_equity: number;
  drawdown_pct: number;
  exposure_pct: number;
  halts: string[];
  open_positions: number;
  last_step: string | null;
};

export type Health = { ok: boolean; last_step_hours_ago: number | null; stale: boolean };

export type Position = {
  symbol: string;
  strategy: string;
  qty: number;
  entry_price: number;
  entry_time: string;
  stop_price: number | null;
  fees: number;
};

export type Trade = {
  id: number;
  symbol: string;
  strategy: string;
  entry_time: string;
  exit_time: string;
  entry_price: number;
  exit_price: number;
  qty: number;
  fees: number;
  pnl: number;
  reason: string;
};

export type Decision = {
  decision_id: string;
  at: string;
  symbol: string | null;
  action: string;
  detail: string;
};

export type EquityPoint = {
  at: string;
  equity: number;
  cash: number;
  exposure: number;
  drawdown_pct: number;
};

export type Config = {
  exchange: string;
  symbols: string[];
  strategy: string;
  params: Record<string, unknown>;
  risk_limits: Record<string, unknown>;
  editable: boolean;
};
