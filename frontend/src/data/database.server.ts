import "@tanstack/react-start/server-only";
import pg from "pg";

let pool: pg.Pool | undefined;
export function database() {
  if (!process.env["DATABASE_URL"]) throw new Error("Set DATABASE_URL in frontend/.env.");
  pool ??= new pg.Pool({
    connectionString: process.env["DATABASE_URL"],
    max: 5,
    connectionTimeoutMillis: 5000,
    idleTimeoutMillis: 10000,
    statement_timeout: 15000,
    options: "-c default_transaction_read_only=on",
  });
  return pool;
}

// Driver errors can contain connection details; return a safe public message.
export async function readRows<T extends pg.QueryResultRow>(
  sql: string,
  values: unknown[] = [],
): Promise<T[]> {
  try {
    return (await database().query<T>(sql, values)).rows;
  } catch {
    throw new Error("Couldn't read stock data. Check the database connection and migrations.");
  }
}
