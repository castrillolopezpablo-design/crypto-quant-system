// Lista blanca de correos con acceso al panel. Sin lista configurada, nadie entra.
export function parseAllowlist(csv: string | undefined): Set<string> {
  return new Set(
    (csv ?? "")
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean),
  );
}

export function isAllowed(email: string | null | undefined, csv: string | undefined): boolean {
  if (!email) return false;
  return parseAllowlist(csv).has(email.trim().toLowerCase());
}
