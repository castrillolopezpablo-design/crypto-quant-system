import { redirect } from "next/navigation";
import { isLoggedIn } from "@/lib/session";
import LoginForm from "./form";

export const dynamic = "force-dynamic";

export default async function LoginPage() {
  if (await isLoggedIn()) redirect("/");
  return (
    <main className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-sm rounded-xl border border-zinc-800 bg-zinc-900 p-6">
        <h1 className="mb-1 text-lg font-semibold">Panel del sistema</h1>
        <p className="mb-6 text-sm text-zinc-400">Acceso privado.</p>
        <LoginForm />
      </div>
    </main>
  );
}
