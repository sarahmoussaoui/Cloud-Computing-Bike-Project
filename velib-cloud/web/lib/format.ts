import type { StationState } from "./types";

const TZ = "Europe/Paris";
const dateTime = new Intl.DateTimeFormat("fr-FR", {
  timeZone: TZ, day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit",
});
const hourOnly = new Intl.DateTimeFormat("fr-FR", { timeZone: TZ, hour: "2-digit", minute: "2-digit" });

export const formatDateTime = (iso: string | null) => (iso ? dateTime.format(new Date(iso)) : "—");
export const formatHour = (iso: string) => hourOnly.format(new Date(iso));

/** Date du jour à Paris au format AAAA-MM-JJ (valeur d'un <input type="date">). */
export const parisDate = (d: Date = new Date()) =>
  new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(d);

export const formatPercent = (rate: number) =>
  `${(rate * 100).toLocaleString("fr-FR", { maximumFractionDigits: 1 })} %`;

export const formatNumber = (n: number) => n.toLocaleString("fr-FR", { maximumFractionDigits: 1 });

export function formatAge(seconds: number | null): string {
  if (seconds === null) return "aucun relevé chargé";
  if (seconds < 90) return "il y a moins de 2 min";
  if (seconds < 3600) return `il y a ${Math.round(seconds / 60)} min`;
  if (seconds < 48 * 3600) return `il y a ${Math.floor(seconds / 3600)} h ${Math.floor((seconds % 3600) / 60)} min`;
  return `il y a ${Math.floor(seconds / 86400)} jours`;
}

export const LOW_BIKES = 2;

export const STATE_LABEL: Record<StationState, string> = {
  available: "Vélos disponibles",
  empty: "Ouverte à la location, zéro vélo",
  closed: "Fermée à la location",
  unknown: "État inconnu",
};

export interface MarkerStyle { fill: string; stroke: string; dash?: string }

export function markerStyle(state: StationState, bikes: number | null): MarkerStyle {
  switch (state) {
    case "empty": return { fill: "#d7263d", stroke: "#7d1020" };
    case "closed": return { fill: "#3d4451", stroke: "#0f1216" };
    case "unknown": return { fill: "#ffffff", stroke: "#6b7280", dash: "3 3" };
    default:
      return bikes !== null && bikes <= LOW_BIKES
        ? { fill: "#f0a202", stroke: "#8a5a00" }
        : { fill: "#1b9e55", stroke: "#0b5d31" };
  }
}
