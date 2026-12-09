import type { EquityPoint } from "@/lib/types";
import { eur } from "@/lib/format";

// Gráfico SVG renderizado en servidor: sin librerías ni JS en el cliente.
export default function EquityChart({ points }: { points: EquityPoint[] }) {
  if (points.length < 2) {
    return <p className="text-sm text-zinc-500">Aún no hay suficientes días para dibujar la curva.</p>;
  }
  const W = 800;
  const H = 220;
  const pad = 8;
  const ys = points.map((p) => p.equity);
  const min = Math.min(...ys);
  const max = Math.max(...ys);
  const span = max - min || 1;
  const x = (i: number) => pad + (i / (points.length - 1)) * (W - 2 * pad);
  const y = (v: number) => H - pad - ((v - min) / span) * (H - 2 * pad);
  const d = points.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.equity).toFixed(1)}`).join("");
  const area = `${d}L${x(points.length - 1)},${H - pad}L${x(0)},${H - pad}Z`;
  return (
    <figure>
      <svg viewBox={`0 0 ${W} ${H}`} className="h-56 w-full" role="img" aria-label="Curva de capital">
        <path d={area} className="fill-emerald-500/10" />
        <path d={d} className="fill-none stroke-emerald-400" strokeWidth={2} vectorEffect="non-scaling-stroke" />
      </svg>
      <figcaption className="mt-1 flex justify-between text-xs text-zinc-500">
        <span>mín. {eur(min)}</span>
        <span>máx. {eur(max)}</span>
      </figcaption>
    </figure>
  );
}
