import { ApiError, Card, Empty } from "@/components/ui";
import { api } from "@/lib/api";
import { dt } from "@/lib/format";

export default async function DecisionsPage() {
  const r = await api.decisions(300);
  if (!r.ok) return <ApiError error={r.error} />;
  return (
    <Card title="Registro de decisiones (auditoría)">
      {r.data.length === 0 ? (
        <Empty>Sin decisiones registradas.</Empty>
      ) : (
        <ul className="divide-y divide-zinc-800 text-sm">
          {r.data.map((d) => (
            <li key={d.decision_id} className="py-2">
              <div className="flex flex-wrap gap-x-3">
                <span className="text-zinc-500">{dt(d.at)}</span>
                <span className="font-medium">{d.action}</span>
                {d.symbol && <span className="text-zinc-400">{d.symbol}</span>}
              </div>
              <pre className="mt-1 overflow-x-auto whitespace-pre-wrap break-all text-xs text-zinc-500">
                {d.detail}
              </pre>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
