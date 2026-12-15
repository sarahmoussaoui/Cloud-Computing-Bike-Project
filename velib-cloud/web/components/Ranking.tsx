"use client";

import { useEffect, useState } from "react";
import { formatDateTime, formatPercent } from "@/lib/format";
import type { RankingResponse } from "@/lib/types";

interface Props {
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export default function Ranking({ selectedId, onSelect }: Props) {
  const [windowHours, setWindowHours] = useState<24 | 168>(24);
  const [data, setData] = useState<RankingResponse | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const response = await fetch(`/api/ranking?hours=${windowHours}`, { cache: "no-store" });
        if (!response.ok) throw new Error();
        const json: RankingResponse = await response.json();
        if (!cancelled) { setData(json); setFailed(false); }
      } catch {
        if (!cancelled) setFailed(true);
      }
    };
    load();
    const timer = setInterval(load, 5 * 60_000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [windowHours]);

  const possibleMinutes = windowHours * 60;

  return (
    <div className="ranking">
      <div className="ranking-head">
        <h2>Stations le plus souvent à vide</h2>
        <div className="segmented" role="group" aria-label="Période">
          <button aria-pressed={windowHours === 24} onClick={() => setWindowHours(24)}>24 h</button>
          <button aria-pressed={windowHours === 168} onClick={() => setWindowHours(168)}>7 jours</button>
        </div>
      </div>

      {failed && <p className="hint">Classement indisponible pour le moment.</p>}
      {!failed && !data && <p className="hint">Chargement…</p>}
      {!failed && data && data.rows.length === 0 && (
        <p className="hint">Aucune station à zéro vélo sur la période, ou données insuffisantes.</p>
      )}
      {!failed && data && data.rows.length > 0 && (
        <>
          <ol className="ranking-list">
            {data.rows.map((row) => (
              <li key={row.station_id}>
                <button
                  className={row.station_id === selectedId ? "selected" : undefined}
                  onClick={() => onSelect(row.station_id)}
                >
                  <span className="rank-name">{row.name}</span>
                  <span className="rank-rate">{formatPercent(row.zero_rate)}</span>
                  <span className="rank-detail">
                    {row.zero_minutes} min à zéro sur {row.hours_with_zero} heure(s) · couverture{" "}
                    {Math.round((row.usable_minutes / possibleMinutes) * 100)} %
                  </span>
                </button>
              </li>
            ))}
          </ol>
          <p className="footnote">
            Taux = minutes exploitables à zéro vélo ÷ minutes exploitables, sur les {windowHours} heures
            qui précèdent la dernière heure calculée ({formatDateTime(data.last_hour)}). Une couverture
            faible rend le taux peu fiable.
          </p>
        </>
      )}
    </div>
  );
}
