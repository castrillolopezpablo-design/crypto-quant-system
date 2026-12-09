import "server-only";
import { redirect } from "next/navigation";
import { isAllowed } from "./allowlist";
import { supabaseServer } from "./supabase";

export async function currentEmail(): Promise<string | null> {
  try {
    const sb = await supabaseServer();
    // getUser valida el JWT contra Supabase (no se fía solo de la cookie).
    const { data } = await sb.auth.getUser();
    const email = data.user?.email ?? null;
    return isAllowed(email, process.env.DASHBOARD_ALLOWED_EMAILS) ? email : null;
  } catch {
    return null;
  }
}

export async function isLoggedIn(): Promise<boolean> {
  return (await currentEmail()) !== null;
}

export async function requireSession(): Promise<string> {
  const email = await currentEmail();
  if (!email) redirect("/login");
  return email;
}

export async function signIn(email: string, password: string): Promise<boolean> {
  if (!isAllowed(email, process.env.DASHBOARD_ALLOWED_EMAILS)) return false;
  try {
    const sb = await supabaseServer();
    const { error } = await sb.auth.signInWithPassword({ email, password });
    return !error;
  } catch {
    return false;
  }
}

export async function signOut(): Promise<void> {
  try {
    await (await supabaseServer()).auth.signOut();
  } catch {
    // sin sesión que cerrar
  }
}
