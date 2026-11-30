import { Pool } from "pg";

/**
 * Conexión a PostgreSQL.
 *
 * La web lee la base de datos directamente, sin pasar por una API intermedia:
 * para listados y fichas no aporta nada y habría que mantener el doble de
 * código. La API en Python queda reservada para la parte de IA.
 *
 * El pool se guarda en el ámbito global porque en desarrollo Next.js recarga
 * los módulos a cada cambio y, sin esto, se abrirían conexiones sin parar.
 */
const globalParaPool = globalThis as unknown as { poolP360?: Pool };

export const pool =
  globalParaPool.poolP360 ??
  new Pool({
    host: process.env.P360_BD_HOST ?? "127.0.0.1",
    port: Number(process.env.P360_BD_PUERTO ?? 5432),
    database: process.env.P360_BD_NOMBRE ?? "politica360",
    user: process.env.P360_BD_USUARIO ?? "p360",
    password: process.env.P360_BD_CLAVE ?? "p360_local",
    max: 5,
    idleTimeoutMillis: 30_000,
  });

if (process.env.NODE_ENV !== "production") globalParaPool.poolP360 = pool;

export async function consultar<T = Record<string, unknown>>(
  sql: string,
  valores: unknown[] = [],
): Promise<T[]> {
  const resultado = await pool.query(sql, valores);
  return resultado.rows as T[];
}

/** Indica si la base de datos responde, para avisar en vez de romper. */
export async function bdDisponible(): Promise<boolean> {
  try {
    await pool.query("SELECT 1");
    return true;
  } catch {
    return false;
  }
}
