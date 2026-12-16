"use client";

import { useEffect, useState } from "react";
import {
  STATE_LABEL, formatDateTime, formatHour, formatNumber, formatPercent, parisDate,
} from "@/lib/format";
import type { HourRow, Station } from "@/lib/types";

export default function StationPanel({ station }: { station: Station | null }) {
  const [date, setDate] = useState(parisDate());
  const [hours, setHours] = useState<HourRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  const stationId = station?.station_id;

  useEffect(() => {
    if (!stationId || !date) return;
    let cancelled = false;
    const load = async () => {
      try {
        const response = await fetch(`/api/stations/${stationId}/hourly?date=${date}`, { cache: "no-store" });
        if (!response.ok) throw new Error();
        const data = await response.json();
        if (!cancelled) { setHours(data.hours); setFailed(false); }
      } catch {
        if (!cancelled) setFailed(true);
      }
    };
    setHours(null);
    load();
    const timer = setInterval(load, 60_000);
    return () => { cancelled = true; clearInterval(timer); };
  }, [stationId, date]);

  if (!station) {
    return <p className="hint">Cliquez sur une station de la carte ou du classement pour afficher son dernier relevé et ses indicateurs heure par heure.</p>;
  }

  const currentHour = new Date();
  currentHour.setMinutes(0, 0, 0);

  return (
    <div className="station">
      <h2>{station.name}</h2>
      <p className="station-code">Station n° {station.station_code ?? station.station_id}</p>

      <p className={`state state-${station.state}`}>{STATE_LABEL[station.state]}</p>

      {station.state === "unknown" ? (
        <p className="hint">
          Cette station figure au référentiel mais son état est absent ou incomplet dans le dernier relevé chargé.
        </p>
      ) : (
        <dl className="facts">
          <div>
            <dt>Vélos disponibles</dt>
            <dd className="big">{station.num_bikes_available ?? "—"}</dd>
            <dd className="detail">
              {station.num_mechanical ?? "—"} mécanique(s) · {station.num_ebike ?? "—"} électrique(s)
            </dd>
          </div>
          <div>
            <dt>Bornettes libres</dt>
            <dd className="big">{station.num_docks_available ?? "—"}</dd>
            <dd className="detail">
              {station.is_returning === 1 ? "retour autorisé" : "retour fermé"}
              {station.capacity ? ` · capacité ${station.capacity}` : ""}
            </dd>
          </div>
        </dl>
      )}

      <dl className="timestamps">
        <dt>Mise à jour Vélib’ (last_reported)</dt>
        <dd>{formatDateTime(station.last_reported)}</dd>
        <dt>Relevé collecté à</dt>
        <dd>{formatDateTime(station.collected_at)}</dd>
      </dl>

      <div className="hourly-head">
        <h3>Indicateurs par heure</h3>
        <label>
          <span className="sr-only">Jour affiché</span>
          <input type="date" value={date} max={parisDate()} onChange={(e) => setDate(e.target.value)} />
        </label>
      </div>

      {failed && <p className="hint">Indicateurs indisponibles pour le moment.</p>}
      {!failed && !hours && <p className="hint">Chargement…</p>}
      {!failed && hours && (
        <table className="hourly">
          <thead>
            <tr>
              <th scope="col">Heure</th>
              <th scope="col">Relevés à zéro vélo</th>
              <th scope="col">Vélos (moy.)</th>
              <th scope="col">Couverture</th>
            </tr>
          </thead>
          <tbody>
            {hours.map((h) => {
              const hourTime = new Date(h.hour_ts).getTime();
              const isCurrent = hourTime === currentHour.getTime();
              // Heure pas encore commencée : rien à mesurer, ce n'est pas un manque de données.
              const isFuture = hourTime > currentHour.getTime();
              return (
                <tr key={h.hour_ts} className={isCurrent ? "current" : undefined}>
                  <th scope="row">
                    {formatHour(h.hour_ts)}
                    {isCurrent && <span className="tag">en cours</span>}
                  </th>
                  {isFuture ? (
                    <td colSpan={2} className="insufficient">à venir</td>
                  ) : h.usable_minutes === 0 || h.zero_rate === null || h.avg_bikes === null ? (
                    <td colSpan={2} className="insufficient">données insuffisantes</td>
                  ) : (
                    <>
                      <td>
                        <span className="rate-bar" aria-hidden="true">
                          <span style={{ width: `${Math.round(h.zero_rate * 100)}%` }} />
                        </span>
                        {formatPercent(h.zero_rate)}
                      </td>
                      <td>{formatNumber(h.avg_bikes)}</td>
                    </>
                  )}
                  <td className={h.usable_minutes < 60 && !isCurrent && !isFuture ? "coverage-partial" : undefined}>
                    {isFuture ? "—" : `${h.usable_minutes}/60`}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <p className="footnote">
        Minute exploitable : relevé présent, nombre de vélos renseigné et station ouverte à la location.
        Couverture = minutes exploitables sur 60. Heures de Paris.
      </p>
    </div>
  );
}
