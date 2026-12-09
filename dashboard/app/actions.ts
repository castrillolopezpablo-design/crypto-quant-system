"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { adminPost } from "@/lib/api";
import { checkPassword } from "@/lib/session-core";
import { endSession, isLoggedIn, startSession } from "@/lib/session";

export type ActionState = { ok: boolean; message: string } | null;

const RESUMABLE = new Set(["max_drawdown", "api_errors", "kill_switch"]);

export async function login(_: ActionState, form: FormData): Promise<ActionState> {
  const password = String(form.get("password") ?? "");
  // Pequeño retardo fijo para frenar fuerza bruta.
  await new Promise((r) => setTimeout(r, 400));
  if (!checkPassword(password, process.env.DASHBOARD_PASSWORD_SHA256)) {
    return { ok: false, message: "Contraseña incorrecta o panel sin configurar." };
  }
  await startSession();
  redirect("/");
}

export async function logout(): Promise<void> {
  await endSession();
  redirect("/login");
}

// Cada acción vuelve a comprobar la sesión: las server actions son endpoints públicos.
async function guard(): Promise<ActionState> {
  if (!(await isLoggedIn())) return { ok: false, message: "Sesión caducada." };
  return null;
}

export async function killSwitch(_: ActionState, form: FormData): Promise<ActionState> {
  const denied = await guard();
  if (denied) return denied;
  if (String(form.get("confirm") ?? "").trim().toUpperCase() !== "PARAR") {
    return { ok: false, message: "Escribe PARAR para confirmar." };
  }
  const r = await adminPost("/api/kill", { who: "dashboard" });
  revalidatePath("/");
  return r.ok
    ? { ok: true, message: "Botón de emergencia activado. No se abrirán nuevas operaciones." }
    : { ok: false, message: `No se pudo activar: ${r.error}` };
}

export async function resume(_: ActionState, form: FormData): Promise<ActionState> {
  const denied = await guard();
  if (denied) return denied;
  const reason = String(form.get("reason") ?? "");
  if (!RESUMABLE.has(reason)) return { ok: false, message: "Motivo no válido." };
  if (String(form.get("confirm") ?? "").trim().toUpperCase() !== "REANUDAR") {
    return { ok: false, message: "Escribe REANUDAR para confirmar." };
  }
  const r =
    reason === "kill_switch"
      ? await adminPost("/api/kill/off", { who: "dashboard" })
      : await adminPost("/api/resume", { reason, who: "dashboard" });
  revalidatePath("/");
  return r.ok
    ? { ok: true, message: `Reanudado (${reason}).` }
    : { ok: false, message: `No se pudo reanudar: ${r.error}` };
}
