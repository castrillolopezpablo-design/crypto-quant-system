"use client";

import { useActionState } from "react";
import { killSwitch, resume, type ActionState } from "@/app/actions";

const REASONS: Record<string, string> = {
  kill_switch: "Botón de emergencia",
  max_drawdown: "Drawdown máximo",
  api_errors: "Errores de API",
};

function Msg({ s }: { s: ActionState }) {
  if (!s) return null;
  return <p className={`text-sm ${s.ok ? "text-emerald-400" : "text-red-400"}`}>{s.message}</p>;
}

export default function EmergencyPanel({ halts }: { halts: string[] }) {
  const [ks, killAction, killing] = useActionState<ActionState, FormData>(killSwitch, null);
  const [rs, resumeAction, resuming] = useActionState<ActionState, FormData>(resume, null);
  const resumable = halts.filter((h) => h in REASONS);
  return (
    <div className="space-y-5">
      <form action={killAction} className="space-y-2">
        <p className="text-sm text-zinc-400">
          Detiene la apertura de nuevas operaciones. Las posiciones abiertas mantienen su stop.
        </p>
        <div className="flex flex-wrap gap-2">
          <input
            name="confirm"
            placeholder="Escribe PARAR"
            autoComplete="off"
            className="min-w-0 flex-1 rounded-md sm:w-40 sm:flex-none border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
          />
          <button
            disabled={killing}
            className="rounded-md bg-red-600 px-4 py-2 text-sm font-semibold text-white hover:bg-red-500 disabled:opacity-50"
          >
            Parada de emergencia
          </button>
        </div>
        <Msg s={ks} />
      </form>

      {resumable.length > 0 && (
        <form action={resumeAction} className="space-y-2 border-t border-zinc-800 pt-4">
          <p className="text-sm text-zinc-400">Reanudar tras revisarlo (queda registrado).</p>
          <div className="flex flex-wrap gap-2">
            <select name="reason" className="rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm">
              {resumable.map((h) => (
                <option key={h} value={h}>
                  {REASONS[h]}
                </option>
              ))}
            </select>
            <input
              name="confirm"
              placeholder="Escribe REANUDAR"
              autoComplete="off"
              className="w-44 rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm"
            />
            <button
              disabled={resuming}
              className="rounded-md border border-zinc-600 px-4 py-2 text-sm hover:bg-zinc-800 disabled:opacity-50"
            >
              Reanudar
            </button>
          </div>
        </form>
      )}
      <Msg s={rs} />
    </div>
  );
}
