import { NextResponse } from "next/server";
import { pool } from "@/lib/db";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const [stations, snapshot] = await Promise.all([
      pool.query(
        `SELECT station_id::text, station_code, name, lat, lon, capacity, collected_at,
                last_reported, num_bikes_available, num_mechanical, num_ebike,
                num_docks_available, is_returning, state
         FROM station_latest
         ORDER BY station_id`,
      ),
      pool.query(
        `SELECT collected_at, loaded_at,
                extract(epoch FROM now() - collected_at)::int AS age_seconds
         FROM ingested_file
         WHERE feed = 'station_status' AND status = 'loaded'
         ORDER BY collected_at DESC
         LIMIT 1`,
      ),
    ]);
    return NextResponse.json({
      snapshot: snapshot.rows[0] ?? { collected_at: null, loaded_at: null, age_seconds: null },
      stations: stations.rows,
    });
  } catch (error) {
    console.error(error);
    return NextResponse.json({ error: "Base de données indisponible" }, { status: 503 });
  }
}
