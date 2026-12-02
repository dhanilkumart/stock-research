// MOCK/DEMO DATA — replace with the real `daily_prices` query (raw, unadjusted EOD OHLCV).
import type { PriceBar } from "@/types/stock";
import { gaussian, hashString, mulberry32 } from "./mock-random";

export const HISTORY_START = "2019-01-01";
export const HISTORY_END = "2026-10-07";

let tradingDays: string[] | null = null;

/** Weekdays only — mirrors that not every calendar date has a trading-day record. */
export function getMockTradingDays(): string[] {
  if (tradingDays) return tradingDays;
  const days: string[] = [];
  const d = new Date(`${HISTORY_START}T00:00:00Z`);
  const end = new Date(`${HISTORY_END}T00:00:00Z`);
  while (d <= end) {
    const wd = d.getUTCDay();
    if (wd !== 0 && wd !== 6) days.push(d.toISOString().slice(0, 10));
    d.setUTCDate(d.getUTCDate() + 1);
  }
  tradingDays = days;
  return days;
}

const closeCache = new Map<string, Float64Array>();

export function getMockCloseSeries(stockId: string): Float64Array {
  const cached = closeCache.get(stockId);
  if (cached) return cached;
  const days = getMockTradingDays();
  const rng = mulberry32(hashString(stockId));
  const start = 15 + Math.pow(rng(), 2.2) * 4200;
  const mu = -0.12 + rng() * 0.42;
  const vol = 0.18 + rng() * 0.4;
  const out = new Float64Array(days.length);
  let p = start;
  let regime = 0;
  for (let i = 0; i < days.length; i++) {
    if (i % 120 === 0) regime = (rng() - 0.5) * 0.35;
    const g = gaussian(rng);
    p *= Math.exp((mu + regime - (vol * vol) / 2) / 252 + (vol / Math.sqrt(252)) * g);
    p = Math.max(p, 1);
    out[i] = Math.round(p * 100) / 100;
  }
  closeCache.set(stockId, out);
  return out;
}

export function getMockPriceHistory(stockId: string): PriceBar[] {
  const days = getMockTradingDays();
  const closes = getMockCloseSeries(stockId);
  const rng = mulberry32(hashString(`${stockId}:ohlv`));
  const baseVol = 2e4 + Math.pow(rng(), 2) * 8e6;
  const r2 = (v: number) => Math.round(v * 100) / 100;
  return days.map((trade_date, i) => {
    const close = closes[i]!;
    const prev = i === 0 ? close : closes[i - 1]!;
    const open = r2(prev * (1 + gaussian(rng) * 0.006));
    const high = r2(Math.max(open, close) * (1 + Math.abs(gaussian(rng)) * 0.008));
    const low = r2(Math.min(open, close) * (1 - Math.abs(gaussian(rng)) * 0.008));
    const move = Math.abs(close / prev - 1);
    const volume = Math.round(baseVol * (0.4 + rng() * 0.9) * (1 + move * 25));
    return { trade_date, open, high, low, close, volume };
  });
}
