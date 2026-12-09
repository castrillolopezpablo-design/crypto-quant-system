import EmergencyPanel from "@/components/EmergencyPanel";
import EquityChart from "@/components/EquityChart";
import { ApiError, Card, Empty, Stat } from "@/components/ui";
import { api, isGithubMode } from "@/lib/api";
import { dt, eur, num, pct } from "@/lib/format";

const HALT_LABEL: Record<string, string> = {
  kill_switch: "Botón de emergencia activo",
  max_drawdown: "Parado por drawdown máximo",
  daily_loss: "Parado por pérdida diaria",
  api_errors: "Parado por errores de API",
  stale_data: "Datos desactualizados",
};

export default async function Overview() {
  const [health, status, positions, equity] = await Promise.all([
    api.health(),
    api.status(),
    api.positions(),
    api.equity(),
  ]);
  if (!status.ok) return <ApiError error={status.error} />;
  const s = status.data;
  const stale = health.ok ? health.data.stale : true;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="rounded-full bg-sky-900/60 px-3 py-1 font-medium uppercase text-sky-200">{s.mode}</span>
        {stale && (
          <span className="rounded-full bg-amber-900/60 px-3 py-1 text-amber-200">
            Sin paso reciente del motor
          </span>
        )}
        {s.halts.map((h) => (
          <span key={h} className="rounded-full bg-red-900/60 px-3 py-1 text-red-200">
            {HALT_LABEL[h] ?? h}
          </span>
        ))}
        <span className="w-full text-zinc-500 sm:ml-auto sm:w-auto">Último paso: {dt(s.last_step)}</span>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <Stat label="Capital" value={eur(s.equity)} />
        <Stat label="Rentabilidad" value={pct(s.return_pct)} tone={s.return_pct >= 0 ? "good" : "bad"} />
        <Stat label="Drawdown" value={pct(s.drawdown_pct)} tone={s.drawdown_pct > 5 ? "bad" : undefined} />
        <Stat label="Exposición" value={pct(s.exposure_pct, 1)} />
        <Stat label="Efectivo" value={eur(s.cash)} />
      </div>

      <Card title="Curva de capital">
        {equity.ok ? <EquityChart points={equity.data} /> : <ApiError error={equity.error} />}
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card title="Posiciones abiertas">
          {!positions.ok ? (
            <ApiError error={positions.error} />
          ) : positions.data.length === 0 ? (
            <Empty>Sin posiciones. El filtro está fuera de mercado.</Empty>
          ) : (
            <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-zinc-500">
                <tr>
                  <th className="pb-2">Activo</th>
                  <th>Cantidad</th>
                  <th>Entrada</th>
                  <th>Stop</th>
                </tr>
              </thead>
              <tbody>
                {positions.data.map((p) => (
                  <tr key={p.symbol} className="border-t border-zinc-800">
                    <td className="py-2">{p.symbol}</td>
                    <td>{num(p.qty)}</td>
                    <td>{eur(p.entry_price)}</td>
                    <td>{p.stop_price ? eur(p.stop_price) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          )}
        </Card>
        <Card title={isGithubMode() ? "Emergencia (todas las carteras)" : "Emergencia"}>
          <EmergencyPanel halts={s.halts} />
        </Card>
      </div>
    </div>
  );
}
