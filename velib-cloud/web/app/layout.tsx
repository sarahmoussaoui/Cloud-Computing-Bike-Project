import type { Metadata } from "next";
import "leaflet/dist/leaflet.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Carte Vélib' — disponibilités et stations à vide",
  description: "Où reste-t-il des vélos ? Quelles stations se retrouvent régulièrement à vide ?",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="fr">
      <body>{children}</body>
    </html>
  );
}
