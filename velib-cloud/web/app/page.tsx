"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import Legend from "@/components/Legend";
import Ranking from "@/components/Ranking";
import StationPanel from "@/components/StationPanel";
import { formatAge, formatDateTime } from "@/lib/format";
import type { Snapshot, Station, StationsResponse } from "@/lib/types";

// Leaflet a besoin de `window` : la carte n'est rendue que dans le navigateur.
const MapView = dynamic(() => import("@/components/MapView"), {
  ssr: false,
  loading: () => <div className="map-loading">Chargement de la carte…</div>,
});

const REFRESH_MS = 60_000;
const STALE_AFTER_S = 5 * 60;

export default function Home() {
  const [stations, setStations] = useState<Station[]>([]);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<"station" | "ranking">("ranking");

  const refresh = useCallback(async () => {
    try {
      const response = await fetch("/api/stations", { cache: "no-store" });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data: StationsResponse = await response.json();
      setStations(data.stations);
      setSnapshot(data.snapshot);
      setError(null);
    } catch {
      setError("Impossible de lire les relevés en base.");
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  const selected = useMemo(
    () => stations.find((s) => s.station_id === selectedId) ?? null,
    [stations, selectedId],
  );

  const counts = useMemo(() => {
    const c = { available: 0, empty: 0, closed: 0, unknown: 0 };
    for (const s of stations) c[s.state] += 1;
    return c;
  }, [stations]);

  const select = useCallback((id: string) => {
    setSelectedId(id);
    setTab("station");
  }, []);

  const stale = snapshot?.age_seconds != null && snapshot.age_seconds > STALE_AFTER_S;

  return (
    <div className="app">
      <header className="topbar">
        <div>
          <h1>Carte Vélib’</h1>
          <p className="subtitle">Disponibilités du dernier relevé chargé et stations régulièrement à vide</p>
        </div>
        <div className="counters" aria-label="Répartition des stations">
          <span><strong>{counts.available}</strong> avec vélos</span>
          <span><strong>{counts.empty}</strong> à zéro vélo</span>
          <span><strong>{counts.closed}</strong> fermées</span>
          <span><strong>{counts.unknown}</strong> état inconnu</span>
        </div>
        <div className={`freshness ${stale ? "freshness-stale" : ""}`} role="status">
          <span className="freshness-label">Dernier relevé chargé</span>
          <span className="freshness-value">
            {snapshot?.collected_at ? formatDateTime(snapshot.collected_at) : "—"}
          </span>
          <span className="freshness-age">
            {snapshot ? formatAge(snapshot.age_seconds) : "…"}
            {stale ? " — chargement en retard" : ""}
          </span>
        </div>
      </header>

      {error && <div className="banner-error" role="alert">{error}</div>}

      <main className="content">
        <section className="map-wrap" aria-label="Carte des stations">
          <MapView stations={stations} selectedId={selectedId} onSelect={select} />
          <Legend />
        </section>

        <aside className="sidebar">
          <nav className="tabs" role="tablist">
            <button role="tab" aria-selected={tab === "ranking"} onClick={() => setTab("ranking")}>
              Souvent à vide
            </button>
            <button role="tab" aria-selected={tab === "station"} onClick={() => setTab("station")}>
              Station
            </button>
          </nav>
          <div className="tab-body">
            {tab === "ranking" ? (
              <Ranking onSelect={select} selectedId={selectedId} />
            ) : (
              <StationPanel station={selected} />
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
