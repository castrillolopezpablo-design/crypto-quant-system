"use client";

import { useActionState } from "react";
import { login, type ActionState } from "../actions";

export default function LoginForm() {
  const [state, action, pending] = useActionState<ActionState, FormData>(login, null);
  return (
    <form action={action} className="space-y-4">
      <input
        type="email"
        name="email"
        required
        autoComplete="username"
        placeholder="Correo"
        className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 outline-none focus:border-zinc-400"
      />
      <input
        type="password"
        name="password"
        required
        autoComplete="current-password"
        placeholder="Contraseña"
        className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-3 py-2 outline-none focus:border-zinc-400"
      />
      <button
        disabled={pending}
        className="w-full rounded-md bg-zinc-100 px-3 py-2 font-medium text-zinc-900 disabled:opacity-50"
      >
        {pending ? "Entrando…" : "Entrar"}
      </button>
      {state && !state.ok && <p className="text-sm text-red-400">{state.message}</p>}
    </form>
  );
}
