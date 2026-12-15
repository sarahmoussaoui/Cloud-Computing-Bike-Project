import { NextResponse } from "next/server";
import { pool } from "@/lib/db";

export const dynamic = "force-dynamic";

// État du chargement vu depuis la base : utile pour suivre une reprise sur erreur.
const SQL = `
SELECT count(*) FILTER (WHERE status = 'loaded')::int    AS files_loaded,
       count(*) FILTER (WHERE status = 'rejected')::int  AS files_rejected,
       count(*) FILTER (WHERE status = 'loaded' AND loaded_at > now() - interval '10 minutes')::int
                                                         AS files_loaded_last_10_min,
       max(collected_at) FILTER (WHERE status = 'loaded') AS last_collected_at,
       max(loaded_at)                                     AS last_loaded_at,
       extract(epoch FROM now() - max(collected_at) FILTER (WHERE status = 'loaded'))::int
                                                         AS lag_seconds
FROM ingested_file
WHERE feed = 'station_status'`;

export async function GET() {
  try {
    const { rows } = await pool.query(SQL);
    return NextResponse.json(rows[0]);
  } catch (error) {
    console.error(error);
    return NextResponse.json({ error: "Base de données indisponible" }, { status: 503 });
  }
}
