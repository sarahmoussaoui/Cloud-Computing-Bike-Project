"use client";

import { useEffect } from "react";
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from "react-leaflet";
import { STATE_LABEL, formatDateTime, markerStyle } from "@/lib/format";
import type { Station } from "@/lib/types";

const PARIS: [number, number] = [48.8566, 2.3522];

function FlyToSelected({ station }: { station: Station | null }) {
  const map = useMap();
  useEffect(() => {
    if (station) map.flyTo([station.lat, station.lon], Math.max(map.getZoom(), 15), { duration: 0.6 });
  }, [map, station?.station_id]); // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

interface Props {
  stations: Station[];
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export default function MapView({ stations, selectedId, onSelect }: Props) {
  const selected = stations.find((s) => s.station_id === selectedId) ?? null;

  return (
    // preferCanvas : ~1 500 marqueurs dessinés sur un seul canvas, fluide même sur mobile.
    <MapContainer center={PARIS} zoom={12} preferCanvas className="map">
      <TileLayer
        attribution='&copy; contributeurs <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> · Données Vélib’ Métropole'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      {stations.map((s) => {
        const style = markerStyle(s.state, s.num_bikes_available);
        const isSelected = s.station_id === selectedId;
        return (
          <CircleMarker
            key={s.station_id}
            center={[s.lat, s.lon]}
            radius={isSelected ? 11 : 6}
            pathOptions={{
              color: isSelected ? "#111827" : style.stroke,
              weight: isSelected ? 3 : 1.5,
              fillColor: style.fill,
              fillOpacity: 0.92,
              dashArray: style.dash,
            }}
            eventHandlers={{ click: () => onSelect(s.station_id) }}
          />
        );
      })}
      {selected && (
        <Popup position={[selected.lat, selected.lon]} offset={[0, -6]} closeButton={false} autoPan={false}>
          <strong>{selected.name}</strong>
          <br />
          {selected.state === "unknown" ? (
            STATE_LABEL.unknown
          ) : (
            <>
              {selected.num_bikes_available ?? "?"} vélo(s) · {STATE_LABEL[selected.state]}
              <br />
              Mise à jour Vélib’ : {formatDateTime(selected.last_reported)}
            </>
          )}
        </Popup>
      )}
      <FlyToSelected station={selected} />
    </MapContainer>
  );
}
