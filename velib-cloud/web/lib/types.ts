export type StationState = "available" | "empty" | "closed" | "unknown";

export interface Station {
  station_id: string;
  station_code: string | null;
  name: string;
  lat: number;
  lon: number;
  capacity: number | null;
  collected_at: string | null;
  last_reported: string | null;
  num_bikes_available: number | null;
  num_mechanical: number | null;
  num_ebike: number | null;
  num_docks_available: number | null;
  is_returning: number | null;
  state: StationState;
}

export interface Snapshot {
  collected_at: string | null; // heure de collecte du dernier relevé chargé
  loaded_at: string | null;
  age_seconds: number | null;
}

export interface StationsResponse {
  snapshot: Snapshot;
  stations: Station[];
}

export interface HourRow {
  hour_ts: string;
  observed_minutes: number;
  usable_minutes: number;
  zero_minutes: number;
  zero_rate: number | null;
  avg_bikes: number | null;
}

export interface RankingRow {
  station_id: string;
  name: string;
  usable_minutes: number;
  zero_minutes: number;
  zero_rate: number;
  hours_with_zero: number;
}

export interface RankingResponse {
  window_hours: number;
  last_hour: string | null;
  rows: RankingRow[];
}
