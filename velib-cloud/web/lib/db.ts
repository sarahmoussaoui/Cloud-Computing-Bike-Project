import { Pool } from "pg";

// L'application ne lit QUE la base (rôle velib_web en lecture seule) :
// elle n'appelle jamais l'API Vélib' ni le data lake.
const globalForPg = globalThis as unknown as { velibPool?: Pool };

export const pool =
  globalForPg.velibPool ??
  new Pool({ connectionString: process.env.DATABASE_URL, max: 5, idleTimeoutMillis: 30_000 });

globalForPg.velibPool = pool;
