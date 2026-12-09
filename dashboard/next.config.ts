import type { NextConfig } from "next";

// Cabeceras de seguridad. Los tokens de la API solo existen en el servidor (sin NEXT_PUBLIC_).
const securityHeaders = [
  { key: "X-Frame-Options", value: "DENY" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const config: NextConfig = {
  poweredByHeader: false,
  output: "standalone", // imagen Docker mínima para desplegar junto al bot
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default config;
