import type { SortDirection, StockFilterState, StockListItem } from "@/types/stock";

export const EMPTY_FILTERS: StockFilterState = {
  query: "",
  industry: "all",
  listing_status: "all",
  min_price: null,
  max_price: null,
};

export type StockSortKey =
  "canonical_name" | "nse_symbol" | "latest_price" | "industry" | "return_1y" | "listing_status";

export function matchesQuery(s: StockListItem, q: string) {
  if (!q) return true;
  const n = q.trim().toLowerCase();
  return (
    s.canonical_name.toLowerCase().includes(n) ||
    s.nse_symbol.toLowerCase().includes(n) ||
    s.bse_code.includes(n)
  );
}

export function applyStockFilters(items: StockListItem[], f: StockFilterState) {
  return items.filter(
    (s) =>
      matchesQuery(s, f.query) &&
      (f.industry === "all" || s.industry === f.industry) &&
      (f.listing_status === "all" || s.listing_status === f.listing_status) &&
      (f.min_price == null || (s.latest_price != null && s.latest_price >= f.min_price)) &&
      (f.max_price == null || (s.latest_price != null && s.latest_price <= f.max_price)),
  );
}

export function sortBy<T>(items: T[], get: (t: T) => string | number | null, dir: SortDirection) {
  const m = dir === "asc" ? 1 : -1;
  return [...items].sort((a, b) => {
    const x = get(a),
      y = get(b);
    if (x == null && y == null) return 0;
    if (x == null) return 1;
    if (y == null) return -1;
    if (typeof x === "number" && typeof y === "number") return (x - y) * m;
    return String(x).localeCompare(String(y)) * m;
  });
}

export const countActiveFilters = (f: StockFilterState) =>
  (f.industry !== "all" ? 1 : 0) +
  (f.listing_status !== "all" ? 1 : 0) +
  (f.min_price != null || f.max_price != null ? 1 : 0);

export function uniqueIndustries(items: StockListItem[]) {
  return [...new Set(items.map((s) => s.industry).filter((x): x is string => !!x))].sort();
}
