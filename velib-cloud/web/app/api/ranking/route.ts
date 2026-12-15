import { NextRequest, NextResponse } from "next/server";
import { pool } from "@/lib/db";

export const dynamic = "force-dynamic";

// Stations le plus souvent à vide sur une fenêtre glissante qui se termine à la
// dernière heure calculée. Le taux est pondéré par les minutes exploitables.
const SQL = `
WITH bounds AS (SELECT max(hour_ts) AS last_hour FROM station_hourly),
agg AS (
  SELECT h.station_id,
         sum(h.usable_minutes)::int                AS usable_minutes,
         sum(h.zero_minutes)::int                  AS zero_minutes,
         count(*) FILTER (WHERE h.zero_minutes > 0)::int AS hours_with_zero
  FROM station_hourly h, bounds b
  WHERE h.hour_ts > b.last_hour - make_interval(hours => $1::int)
  GROUP BY h.station_id
)
SELECT s.station_id::text, s.name, a.usable_minutes, a.zero_minutes, a.hours_with_zero,
       a.zero_minutes::float8 / a.usable_minutes AS zero_rate,
       (SELECT last_hour FROM bounds)            AS last_hour
FROM agg a
JOIN station s USING (station_id)
WHERE a.usable_minutes > 0 AND a.zero_minutes > 0
ORDER BY zero_rate DESC, a.zero_minutes DESC, s.name
LIMIT 25`;

export async function GET(request: NextRequest) {
  const hours = request.nextUrl.searchParams.get("hours") === "168" ? 168 : 24;
  try {
    const { rows } = await pool.query(SQL, [hours]);
    return NextResponse.json({
      window_hours: hours,
      last_hour: rows[0]?.last_hour ?? null,
      rows: rows.map(({ last_hour: _ignored, ...row }) => row),
    });
  } catch (error) {
    console.error(error);
    return NextResponse.json({ error: "Base de données indisponible" }, { status: 503 });
  }
}
