export const eur = (v: number) =>
  new Intl.NumberFormat("es-ES", { style: "currency", currency: "EUR" }).format(v);
export const pct = (v: number, d = 2) => `${v.toFixed(d).replace(".", ",")} %`;
export const num = (v: number, d = 6) =>
  new Intl.NumberFormat("es-ES", { maximumFractionDigits: d }).format(v);
export const dt = (s: string | null) =>
  s
    ? new Intl.DateTimeFormat("es-ES", {
        dateStyle: "short",
        timeStyle: "short",
        timeZone: "Europe/Madrid",
      }).format(new Date(s.endsWith("Z") || s.includes("+") ? s : `${s}Z`))
    : "—";
