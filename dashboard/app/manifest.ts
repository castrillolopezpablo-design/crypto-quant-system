import type { MetadataRoute } from "next";

// Permite instalar el panel como app en el móvil o el PC ("Añadir a pantalla de inicio").
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "CQS · Panel del bot",
    short_name: "CQS",
    description: "Supervisión del bot de trading (paper) y botón de emergencia",
    start_url: "/",
    scope: "/",
    display: "standalone",
    orientation: "portrait",
    background_color: "#09090b",
    theme_color: "#09090b",
    lang: "es",
    icons: [
      { src: "/icon-192.png", sizes: "192x192", type: "image/png" },
      { src: "/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/icon-maskable-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
    ],
  };
}
