import { ApiError, Card } from "@/components/ui";
import { api } from "@/lib/api";

function Rows({ obj }: { obj: Record<string, unknown> }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
      {Object.entries(obj).map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-zinc-500">{k}</dt>
          <dd className="font-mono">{typeof v === "object" ? JSON.stringify(v) : String(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

export default async function ConfigPage() {
  const r = await api.config();
  if (!r.ok) return <ApiError error={r.error} />;
  const c = r.data;
  return (
    <div className="space-y-6">
      <p className="text-sm text-zinc-400">
        Solo lectura. Los límites de riesgo únicamente se cambian a mano en el servidor; ni el panel ni
        ningún modelo de IA pueden modificarlos.
      </p>
      <Card title="Estrategia">
        <Rows obj={{ exchange: c.exchange, símbolos: c.symbols.join(", "), estrategia: c.strategy, ...c.params }} />
      </Card>
      <Card title="Límites de riesgo">
        <Rows obj={c.risk_limits} />
      </Card>
    </div>
  );
}
