import "@tanstack/react-start/server-only";
import { readRows } from "./database.server";
import type {
  PerformanceQuery,
  PerformanceResult,
  PriceBar,
  QvtAnalysis,
  StockListItem,
  SwotAnalysis,
} from "@/types/stock";

// The existing (stock_id, trade_date) index supports the lateral lookups.
const stockQuotes = `
  SELECT s.id::text, s.canonical_name, coalesce(s.nse_symbol, '') AS nse_symbol,
    coalesce(s.bse_code, '') AS bse_code, coalesce(s.isin, '') AS isin,
    coalesce(s.dhan_security_id, '') AS dhan_security_id, s.industry, s.listing_status,
    latest.close::float8 AS latest_price, to_char(latest.trade_date, 'YYYY-MM-DD') AS latest_trade_date,
    ((latest.close - prior.close) / prior.close * 100)::float8 AS return_1y
  FROM stocks s
  LEFT JOIN LATERAL (
    SELECT close, trade_date FROM daily_prices WHERE stock_id = s.id ORDER BY trade_date DESC LIMIT 1
  ) latest ON true
  LEFT JOIN LATERAL (
    SELECT close FROM daily_prices WHERE stock_id = s.id
      AND trade_date <= (latest.trade_date - interval '1 year')::date
    ORDER BY trade_date DESC LIMIT 1
  ) prior ON true`;

export const stockList = () => readRows<StockListItem>(`${stockQuotes} ORDER BY s.canonical_name`);
export async function dateBounds() {
  return (
    await readRows<{ first: string | null; latest: string | null }>(`
    SELECT to_char(min(trade_date), 'YYYY-MM-DD') AS first,
      to_char(max(trade_date), 'YYYY-MM-DD') AS latest FROM daily_prices`)
  )[0]!;
}
export const priceHistory = (id: string) =>
  readRows<PriceBar>(
    `
  SELECT to_char(trade_date, 'YYYY-MM-DD') AS trade_date,
    open::float8, high::float8, low::float8, close::float8, volume::float8
  FROM daily_prices WHERE stock_id = $1::uuid
    AND open IS NOT NULL AND high IS NOT NULL AND low IS NOT NULL AND volume IS NOT NULL
  ORDER BY trade_date`,
    [id],
  );
export async function qvt(id: string): Promise<QvtAnalysis | null> {
  return (
    (
      await readRows<QvtAnalysis>(
        `
    SELECT quality_score, quality_insight, valuation_score, valuation_insight,
      technical_score, technical_insight, to_char(analysis_date, 'YYYY-MM-DD') AS analysis_date
    FROM trendlyne_qvt WHERE stock_id = $1::uuid ORDER BY analysis_date DESC LIMIT 1`,
        [id],
      )
    )[0] ?? null
  );
}
export async function swot(id: string): Promise<SwotAnalysis | null> {
  return (
    (
      await readRows<SwotAnalysis>(
        `
    SELECT strengths_count, strengths_text, weakness_count, weakness_text,
      opportunities_count, opportunities_text, threats_count, threats_text,
      to_char(analysis_date, 'YYYY-MM-DD') AS analysis_date
    FROM trendlyne_swot WHERE stock_id = $1::uuid ORDER BY analysis_date DESC LIMIT 1`,
        [id],
      )
    )[0] ?? null
  );
}
export async function performance(q: PerformanceQuery): Promise<PerformanceResult[]> {
  const rows = await readRows<
    StockListItem & {
      start_date: string;
      start_price: number;
      end_date: string;
      end_price: number;
      return_pct: number;
    }
  >(
    `
    WITH quotes AS (${stockQuotes}), ranges AS (
      SELECT quotes.*, to_char(first.trade_date, 'YYYY-MM-DD') AS start_date,
        first.close::float8 AS start_price, to_char(last.trade_date, 'YYYY-MM-DD') AS end_date,
        last.close::float8 AS end_price, ((last.close-first.close)/first.close*100)::float8 AS return_pct
      FROM quotes
      JOIN LATERAL (
        SELECT trade_date, close FROM daily_prices WHERE stock_id = quotes.id::uuid
          AND trade_date BETWEEN $1::date AND $2::date ORDER BY trade_date ASC LIMIT 1
      ) first ON true
      JOIN LATERAL (
        SELECT trade_date, close FROM daily_prices WHERE stock_id = quotes.id::uuid
          AND trade_date BETWEEN $1::date AND $2::date ORDER BY trade_date DESC LIMIT 1
      ) last ON first.trade_date < last.trade_date
      WHERE ($3 = 'all' OR industry = $3) AND ($4 = 'all' OR listing_status = $4)
        AND ($5::float8 IS NULL OR latest_price >= $5::float8)
        AND ($6::float8 IS NULL OR latest_price <= $6::float8)
    ) SELECT * FROM ranges WHERE
      CASE $7 WHEN 'gt' THEN return_pct > $8::float8 WHEN 'gte' THEN return_pct >= $8::float8
        WHEN 'lt' THEN return_pct < $8::float8 WHEN 'lte' THEN return_pct <= $8::float8
        WHEN 'between' THEN return_pct BETWEEN LEAST($8::float8, $9::float8) AND GREATEST($8::float8, $9::float8)
        ELSE false END ORDER BY return_pct DESC`,
    [
      q.from,
      q.to,
      q.industry,
      q.listing_status,
      q.min_price,
      q.max_price,
      q.operator,
      q.value,
      q.value2 ?? q.value,
    ],
  );
  return rows.map(({ start_date, start_price, end_date, end_price, return_pct, ...stock }) => ({
    stock,
    start_date,
    start_price,
    end_date,
    end_price,
    return_pct,
  }));
}
