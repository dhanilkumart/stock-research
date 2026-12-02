/** Live data boundary. No mock fallbacks. */
import {
  listStocks,
  readDateBounds,
  readHistory,
  readQvt,
  readSwot,
  screenPerformance,
  startHistoricalCollection,
  readHistoricalCollection,
  resumeHistoricalCollection,
  readHistoricalCollectionConfig,
} from "./stock-functions";
import type { MarketStats, PerformanceQuery, StockListItem } from "@/types/stock";
import type { CollectionInput } from "@/lib/collection";
let stockListRequest: ReturnType<typeof listStocks> | undefined;
export const fetchStockList = () => {
  if (!stockListRequest) {
    const current = listStocks().finally(() => {
      if (stockListRequest === current) stockListRequest = undefined;
    });
    stockListRequest = current;
  }
  return stockListRequest;
};
export const fetchDateBounds = () => readDateBounds();
export const fetchPriceHistory = (stockId: string) => readHistory({ data: stockId });
export const fetchQvt = (stockId: string) => readQvt({ data: stockId });
export const fetchSwot = (stockId: string) => readSwot({ data: stockId });
export const fetchPerformanceScreen = (q: PerformanceQuery) => screenPerformance({ data: q });
export const fetchCollectionConfig = () => readHistoricalCollectionConfig();
export const startCollection = (input: CollectionInput) =>
  startHistoricalCollection({ data: input });
export const readCollection = (id: string) => readHistoricalCollection({ data: id });
export const resumeCollection = (id: string) => resumeHistoricalCollection({ data: id });

const completed = new Set<string>();
const EVENT = "stock-research:prices-updated";
let storageBridge = false;
function deliver(id: string, stockId: string) {
  if (completed.has(id)) return false;
  completed.add(id);
  stockListRequest = undefined; // Do not share a pre-import request with refresh subscribers.
  window.dispatchEvent(new CustomEvent(EVENT, { detail: { stockId } }));
  return true;
}
export function publishStockImport(operationId: string, stockId: string) {
  if (!deliver(operationId, stockId)) return;
  try {
    localStorage.setItem(EVENT, JSON.stringify({ operationId, stockId }));
  } catch {
    /* Refresh still works in this tab. */
  }
}
export function subscribeStockDataChanges(callback: (stockId: string) => void) {
  if (!storageBridge) {
    storageBridge = true;
    window.addEventListener("storage", (event) => {
      if (event.key !== EVENT || !event.newValue) return;
      try {
        const data = JSON.parse(event.newValue);
        if (typeof data.operationId === "string" && typeof data.stockId === "string")
          deliver(data.operationId, data.stockId);
      } catch {
        /* Ignore damaged local references. */
      }
    });
  }
  const handler = (event: Event) =>
    callback((event as CustomEvent<{ stockId: string }>).detail.stockId);
  window.addEventListener(EVENT, handler);
  return () => window.removeEventListener(EVENT, handler);
}
export function computeMarketStats(list: StockListItem[]): MarketStats {
  return {
    universe: list.length,
    active: list.filter((s) => s.listing_status === "active").length,
    industries: new Set(list.map((s) => s.industry).filter(Boolean)).size,
    up_1y: list.filter((s) => s.return_1y != null && s.return_1y > 0).length,
    down_1y: list.filter((s) => s.return_1y != null && s.return_1y < 0).length,
  };
}
