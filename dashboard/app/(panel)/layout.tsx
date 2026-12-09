import Link from "next/link";
import { requireSession } from "@/lib/session";
import { logout } from "../actions";

export const dynamic = "force-dynamic";

const NAV = [
  { href: "/", label: "Resumen" },
  { href: "/trades", label: "Operaciones" },
  { href: "/decisions", label: "Decisiones" },
  { href: "/config", label: "Configuración" },
];

export default async function PanelLayout({ children }: { children: React.ReactNode }) {
  await requireSession();
  return (
    <div className="mx-auto max-w-6xl px-4 py-6">
      <header className="mb-6 flex items-center justify-between gap-4">
        <div className="flex min-w-0 items-center gap-6">
          <span className="font-semibold">CQS</span>
          <nav className="flex gap-4 overflow-x-auto whitespace-nowrap text-sm text-zinc-400">
            {NAV.map((n) => (
              <Link key={n.href} href={n.href} className="hover:text-zinc-100">
                {n.label}
              </Link>
            ))}
          </nav>
        </div>
        <form action={logout}>
          <button className="text-sm text-zinc-500 hover:text-zinc-200">Salir</button>
        </form>
      </header>
      {children}
    </div>
  );
}
