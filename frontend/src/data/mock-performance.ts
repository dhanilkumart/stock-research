// MOCK/DEMO — local stand-in for the PostgreSQL performance query/RPC.
// Return % = ((End Price - Start Price) / Start Price) × 100,
// using the first trading day on/after `from` and the last trading day on/before `to`.
import type { PerformanceQuery, PerformanceResult, StockListItem } from "@/types/stock";
import { matchesReturn } from "@/lib/performance";
import { getMockCloseSeries, getMockTradingDays } from "./mock-price-history";

function firstOnOrAfter(days: string[], d: string) {
  let lo = 0,
    hi = days.length - 1,
    ans = -1;
  while (lo <= hi) {
    const m = (lo + hi) >> 1;
    if (days[m]! >= d) {
      ans = m;
      hi = m - 1;
    } else lo = m + 1;
  }
  return ans;
}
function lastOnOrBefore(days: string[], d: string) {
  let lo = 0,
    hi = days.length - 1,
    ans = -1;
  while (lo <= hi) {
    const m = (lo + hi) >> 1;
    if (days[m]! <= d) {
      ans = m;
      lo = m + 1;
    } else hi = m - 1;
  }
  return ans;
}

export function resolveTradingRange(from: string, to: string) {
  const days = getMockTradingDays();
  const s = firstOnOrAfter(days, from);
  const e = lastOnOrBefore(days, to);
  if (s < 0 || e < 0 || s >= e) return null;
  return { startIdx: s, endIdx: e, start_date: days[s]!, end_date: days[e]! };
}

export function runMockPerformanceScreen(
  stocks: StockListItem[],
  q: PerformanceQuery,
): PerformanceResult[] {
  const range = resolveTradingRange(q.from, q.to);
  if (!range) return [];
  const out: PerformanceResult[] = [];
  for (const stock of stocks) {
    if (q.industry !== "all" && stock.industry !== q.industry) continue;
    if (q.listing_status !== "all" && stock.listing_status !== q.listing_status) continue;
    const c = getMockCloseSeries(stock.id);
    const start_price = c[range.startIdx]!;
    const end_price = c[range.endIdx]!;
    if (q.min_price != null && end_price < q.min_price) continue;
    if (q.max_price != null && end_price > q.max_price) continue;
    const return_pct = ((end_price - start_price) / start_price) * 100;
    if (!matchesReturn(return_pct, q.operator, q.value, q.value2)) continue;
    out.push({
      stock,
      start_date: range.start_date,
      start_price,
      end_date: range.end_date,
      end_price,
      return_pct,
    });
  }
  return out;
}
