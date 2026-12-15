import { LOW_BIKES, markerStyle } from "@/lib/format";

const ITEMS = [
  { label: "Vélos disponibles", style: markerStyle("available", 10) },
  { label: `Peu de vélos (${LOW_BIKES} ou moins)`, style: markerStyle("available", 1) },
  { label: "Ouverte à la location, zéro vélo", style: markerStyle("empty", 0) },
  { label: "Fermée à la location", style: markerStyle("closed", null) },
  { label: "État inconnu (absente du dernier relevé)", style: markerStyle("unknown", null) },
];

export default function Legend() {
  return (
    <ul className="legend" aria-label="Légende">
      {ITEMS.map(({ label, style }) => (
        <li key={label}>
          <span
            className="dot"
            style={{
              background: style.fill,
              border: `2px ${style.dash ? "dashed" : "solid"} ${style.stroke}`,
            }}
          />
          {label}
        </li>
      ))}
    </ul>
  );
}
