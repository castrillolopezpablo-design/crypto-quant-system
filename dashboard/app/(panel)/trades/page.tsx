import { ApiError, Card, Empty } from "@/components/ui";
import { api } from "@/lib/api";
import { dt, eur, num } from "@/lib/format";

export default async function TradesPage() {
  const r = await api.trades(500);
  if (!r.ok) return <ApiError error={r.error} />;
  const t = r.data;
  const pnl = t.reduce((a, x) => a + x.pnl, 0);
  const fees = t.reduce((a, x) => a + x.fees, 0);
  const wins = t.filter((x) => x.pnl > 0).length;
  return (
    <Card title={`Operaciones cerradas (${t.length})`}>
      {t.length === 0 ? (
        <Empty>Todavía no hay operaciones cerradas.</Empty>
      ) : (
        <>
          <p className="mb-3 text-sm text-zinc-400">
            Resultado neto {eur(pnl)} · comisiones {eur(fees)} · aciertos {wins}/{t.length}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-zinc-500">
                <tr>
                  <th className="pb-2">Activo</th>
                  <th>Entrada</th>
                  <th>Salida</th>
                  <th>Cantidad</th>
                  <th>P. entrada</th>
                  <th>P. salida</th>
                  <th>Resultado</th>
                  <th>Motivo</th>
                </tr>
              </thead>
              <tbody>
                {t.map((x) => (
                  <tr key={x.id} className="border-t border-zinc-800">
                    <td className="py-2">{x.symbol}</td>
                    <td>{dt(x.entry_time)}</td>
                    <td>{dt(x.exit_time)}</td>
                    <td>{num(x.qty)}</td>
                    <td>{eur(x.entry_price)}</td>
                    <td>{eur(x.exit_price)}</td>
                    <td className={x.pnl >= 0 ? "text-emerald-400" : "text-red-400"}>{eur(x.pnl)}</td>
                    <td className="text-zinc-400">{x.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
}
