/**
 * Data contract types. Fields on `Stock`, `PriceBar`, `QvtAnalysis` and
 * `SwotAnalysis` mirror the existing backend. `StockQuote` and performance
 * values are derived (calculated from daily prices), not stored backend fields.
 */

export type ListingStatus = "active" | "suspended" | "delisted";

export interface Stock {
  id: string;
  canonical_name: string;
  nse_symbol: string;
  bse_code: string;
  isin: string;
  dhan_security_id: string;
  industry: string | null;
  listing_status: ListingStatus;
}

/** Derived from the latest daily price rows. */
export interface StockQuote {
  latest_price: number | null;
  latest_trade_date: string | null;
  /** 1-year return % calculated from closes. */
  return_1y: number | null;
}

export type StockListItem = Stock & StockQuote;

export interface PriceBar {
  trade_date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface QvtAnalysis {
  quality_score: number | null;
  quality_insight: string | null;
  valuation_score: number | null;
  valuation_insight: string | null;
  technical_score: number | null;
  technical_insight: string | null;
  analysis_date: string;
}

export interface SwotAnalysis {
  strengths_count: number | null;
  strengths_text: string | null;
  weakness_count: number | null;
  weakness_text: string | null;
  opportunities_count: number | null;
  opportunities_text: string | null;
  threats_count: number | null;
  threats_text: string | null;
  analysis_date: string;
}

export type ReturnOperator = "gt" | "gte" | "lt" | "lte" | "between";

export interface StockFilterState {
  query: string;
  industry: string | "all";
  listing_status: ListingStatus | "all";
  min_price: number | null;
  max_price: number | null;
}

export interface PerformanceQuery {
  from: string;
  to: string;
  operator: ReturnOperator;
  value: number;
  value2: number | null;
  industry: string | "all";
  listing_status: ListingStatus | "all";
  min_price: number | null;
  max_price: number | null;
}

export interface PerformanceResult {
  stock: StockListItem;
  start_date: string;
  start_price: number;
  end_date: string;
  end_price: number;
  return_pct: number;
}

export type SortDirection = "asc" | "desc";

/* ---- Canonical names used across the UI (aliases keep older names working) ---- */
/** One row of the backend `daily_prices` table (raw, unadjusted EOD OHLCV). */
export type DailyPrice = PriceBar;
export type QVTAnalysis = QvtAnalysis;
export type SWOTAnalysis = SwotAnalysis;
export type PerformanceFilter = PerformanceQuery;

/** Trailing returns calculated from daily closes — derived, not a stored backend field. */
export interface StockPerformance {
  stock_id: string;
  return_1y: number | null;
  return_3y: number | null;
  return_5y: number | null;
}

/** Dashboard statistics — calculated from the stock universe. */
export interface MarketStats {
  universe: number;
  active: number;
  industries: number;
  up_1y: number;
  down_1y: number;
}
