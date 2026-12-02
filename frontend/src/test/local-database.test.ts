// @vitest-environment node
import { afterAll, describe, expect, it, vi } from "vitest";

vi.mock("@tanstack/react-start/server-only", () => ({}));

// Opt-in and read-only; never connects to stock_research_test or inserts fixtures.
const enabled = process.env["RUN_LOCAL_READ_TESTS"] === "1";
describe.skipIf(!enabled)("local PostgreSQL read integration", () => {
  it("reads real identities, snapshots, history and performance queries", async () => {
    process.loadEnvFile(".env");
    const url = new URL(process.env["DATABASE_URL"]!);
    expect(url.hostname).toBe("127.0.0.1");
    expect(url.port).toBe("5440");
    expect(url.pathname).toBe("/stock_research");
    const queries = await import("@/data/stock-queries.server");
    const stocks = await queries.stockList();
    expect(stocks.length).toBeGreaterThan(0);
    const reliance = stocks.find((s) => s.nse_symbol === "RELIANCE")!;
    expect(reliance.id).toMatch(/^[0-9a-f-]{36}$/);
    const history = await queries.priceHistory(reliance.id);
    expect(history.map((d) => d.trade_date)).toEqual(history.map((d) => d.trade_date).sort());
    const qvt = await queries.qvt(reliance.id);
    expect(qvt?.analysis_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect((await queries.swot(reliance.id))?.analysis_date).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    for (const operator of ["gt", "gte", "lt", "lte", "between"] as const) {
      const rows = await queries.performance({
        from: "2020-01-01",
        to: "2026-11-20",
        operator,
        value: 0,
        value2: 100,
        industry: "all",
        listing_status: "all",
        min_price: null,
        max_price: null,
      });
      for (const row of rows) {
        expect(row.start_date >= "2020-01-01" && row.end_date <= "2026-11-20").toBe(true);
        expect(row.return_pct).toBeCloseTo(
          ((row.end_price - row.start_price) / row.start_price) * 100,
        );
      }
    }
    expect(await queries.dateBounds()).toHaveProperty("latest");
  });
  afterAll(async () => {
    if (enabled) {
      const { database } = await import("@/data/database.server");
      await database().end();
    }
  });
});
