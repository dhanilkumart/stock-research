import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { SortDirection, StockFilterState, StockListItem } from "@/types/stock";
import { fetchStockList, subscribeStockDataChanges } from "@/data/stock-data-source";
import {
  applyStockFilters,
  EMPTY_FILTERS,
  sortBy,
  uniqueIndustries,
  type StockSortKey,
} from "@/lib/stock-filters";

/** Loads the stock universe and exposes filter + sort state. */
export function useStockList(initialSort: StockSortKey = "canonical_name") {
  const [all, setAll] = useState<StockListItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<StockFilterState>(EMPTY_FILTERS);
  const [sortKey, setSortKey] = useState<StockSortKey>(initialSort);
  const [sortDir, setSortDir] = useState<SortDirection>("asc");

  const request = useRef(0);
  const invalidate = useCallback(() => {
    request.current++;
  }, []);
  const load = useCallback(() => {
    const token = ++request.current;
    setError(null);
    fetchStockList()
      .then((value) => {
        if (token === request.current) setAll(value);
      })
      .catch(() => {
        if (token === request.current) setError("Couldn't load stocks.");
      });
  }, []);
  useEffect(() => {
    load();
    const unsubscribe = subscribeStockDataChanges(load);
    return () => {
      invalidate();
      unsubscribe();
    };
  }, [load, invalidate]);

  const onSort = (k: StockSortKey) => {
    if (k === sortKey) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else {
      setSortKey(k);
      setSortDir(k === "latest_price" || k === "return_1y" ? "desc" : "asc");
    }
  };

  const rows = useMemo(() => {
    if (!all) return [];
    return sortBy(
      applyStockFilters(all, filters),
      (s) => s[sortKey] as string | number | null,
      sortDir,
    );
  }, [all, filters, sortKey, sortDir]);

  const industries = useMemo(() => (all ? uniqueIndustries(all) : []), [all]);

  return {
    all,
    rows,
    loading: !all && !error,
    error,
    reload: load,
    filters,
    setFilters,
    sortKey,
    sortDir,
    onSort,
    industries,
  };
}
