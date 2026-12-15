import { NextRequest, NextResponse } from "next/server";
import { pool } from "@/lib/db";

export const dynamic = "force-dynamic";

// Les 24 heures (23 ou 25 les jours de changement d'heure) d'une journée de Paris.
// Les heures sans aucune ligne ressortent avec 0 minute exploitable.
const SQL = `
WITH hours AS (
  SELECT generate_series(
           ($2::date)::timestamp AT TIME ZONE 'Europe/Paris',
           (($2::date + 1)::timestamp AT TIME ZONE 'Europe/Paris') - interval '1 hour',
           interval '1 hour') AS hour_ts
)
SELECT h.hour_ts,
       coalesce(s.observed_minutes, 0) AS observed_minutes,
       coalesce(s.usable_minutes, 0)   AS usable_minutes,
       coalesce(s.zero_minutes, 0)     AS zero_minutes,
       s.zero_rate::float8             AS zero_rate,
       s.avg_bikes::float8             AS avg_bikes
FROM hours h
LEFT JOIN station_hourly s ON s.station_id = $1::bigint AND s.hour_ts = h.hour_ts
ORDER BY h.hour_ts`;

export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const date = request.nextUrl.searchParams.get("date") ?? "";
  if (!/^\d{1,19}$/.test(id) || !/^\d{4}-\d{2}-\d{2}$/.test(date)) {
    return NextResponse.json({ error: "Paramètres invalides" }, { status: 400 });
  }
  try {
    const { rows } = await pool.query(SQL, [id, date]);
    return NextResponse.json({ station_id: id, date, hours: rows });
  } catch (error) {
    console.error(error);
    return NextResponse.json({ error: "Base de données indisponible" }, { status: 503 });
  }
}
