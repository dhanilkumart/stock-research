import { useMemo, useState } from "react";
import type { PerformanceResult, SortDirection } from "@/types/stock";
import { formatDate, formatINR } from "@/lib/format";
import { sortBy } from "@/lib/stock-filters";
import { ReturnValue, SortHeader, StatusBadge } from "@/components/stocks/StockBits";
import { StockTableSkeleton } from "@/components/stocks/StockTableHeader";
import { EmptyState } from "@/components/stocks/EmptyState";
import { useStockModal } from "@/components/stocks/StockModalContext";

type Key = "name" | "symbol" | "start" | "end" | "ret" | "industry" | "status";
const GET: Record<Key, (r: PerformanceResult) => string | number | null> = {
  name: (r) => r.stock.canonical_name,
  symbol: (r) => r.stock.nse_symbol,
  start: (r) => r.start_price,
  end: (r) => r.end_price,
  ret: (r) => r.return_pct,
  industry: (r) => r.stock.industry,
  status: (r) => r.stock.listing_status,
};

export function PerformanceResults({
  results,
  loading,
  onReset,
}: {
  results: PerformanceResult[] | null;
  loading?: boolean;
  onReset?: () => void;
}) {
  const { openStock } = useStockModal();
  const [key, setKey] = useState<Key>("ret");
  const [dir, setDir] = useState<SortDirection>("desc");
  const rows = useMemo(() => (results ? sortBy(results, GET[key], dir) : []), [results, key, dir]);
  const sort = (k: Key) => {
    if (k === key) setDir(dir === "asc" ? "desc" : "asc");
    else {
      setKey(k);
      setDir("desc");
    }
  };
  const h = (k: Key, l: string, right?: boolean) => (
    <div
      role="columnheader"
      className={k === "industry" ? "pl-6" : k === "status" ? "pl-4" : undefined}
    >
      <SortHeader
        label={l}
        active={key === k}
        dir={dir}
        onClick={() => sort(k)}
        align={right ? "right" : "left"}
      />
    </div>
  );
  const first = results?.[0];

  return (
    <div className="overflow-hidden rounded-md border border-border bg-surface">
      {first && !loading && (
        <div className="flex flex-wrap gap-x-6 gap-y-1 border-b border-border px-3 py-2 text-xs text-muted-foreground">
          <span>
            First result start:{" "}
            <span className="font-mono text-foreground">{formatDate(first.start_date)}</span>
          </span>
          <span>
            First result end:{" "}
            <span className="font-mono text-foreground">{formatDate(first.end_date)}</span>
          </span>
        </div>
      )}
      <div
        role="table"
        aria-label="Performance results"
        className="max-h-[calc(100vh-20rem)] min-h-64 overflow-auto"
      >
        <div className="md:min-w-[1000px]">
          <div
            role="row"
            className="sticky top-0 z-10 hidden h-9 border-b border-border bg-surface-raised px-3 md:grid grid-perf"
          >
            {h("name", "Company")}
            {h("symbol", "NSE Symbol")}
            {h("start", "Start Price", true)}
            {h("end", "End Price", true)}
            {h("ret", "Return %", true)}
            {h("industry", "Industry")}
            {h("status", "Status")}
          </div>
          {loading ? (
            <StockTableSkeleton />
          ) : rows.length === 0 ? (
            <EmptyState
              title={
                results ? "No stocks match this return filter" : "Set a period and return condition"
              }
              description={
                results
                  ? "Try a lower threshold, a different period, or fewer filters."
                  : "Then press Apply Filters to screen the stock universe."
              }
              onReset={results ? onReset : undefined}
            />
          ) : (
            <div role="rowgroup">
              {rows.map((r) => (
                <div
                  key={r.stock.id}
                  role="row"
                  tabIndex={0}
                  onClick={() => openStock(r.stock)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") openStock(r.stock);
                  }}
                  className="cursor-pointer border-b border-border/70 text-sm hover:bg-accent/60 focus-visible:bg-accent/60 focus-visible:outline-none"
                >
                  <div className="hidden h-11 px-3 md:grid grid-perf">
                    <div role="cell" className="truncate pr-3 font-medium">
                      {r.stock.canonical_name}
                    </div>
                    <div role="cell" className="font-mono text-xs text-primary">
                      {r.stock.nse_symbol}
                    </div>
                    <div role="cell" className="text-right font-mono tabular text-muted-foreground">
                      {formatINR(r.start_price)}
                      <span className="block text-[10px] text-muted-foreground">
                        {formatDate(r.start_date)}
                      </span>
                    </div>
                    <div role="cell" className="text-right font-mono tabular">
                      {formatINR(r.end_price)}
                      <span className="block text-[10px] text-muted-foreground">
                        {formatDate(r.end_date)}
                      </span>
                    </div>
                    <div role="cell" className="text-right">
                      <ReturnValue value={r.return_pct} className="font-medium" />
                    </div>
                    <div role="cell" className="truncate pl-6 text-muted-foreground">
                      {r.stock.industry ?? "—"}
                    </div>
                    <div role="cell" className="pl-4">
                      <StatusBadge status={r.stock.listing_status} />
                    </div>
                  </div>
                  <div className="flex items-center justify-between gap-3 px-3 py-2.5 md:hidden">
                    <div className="min-w-0">
                      <div className="truncate font-medium">{r.stock.canonical_name}</div>
                      <div className="font-mono text-xs text-muted-foreground">
                        <span className="text-primary">{r.stock.nse_symbol}</span> ·{" "}
                        {formatINR(r.start_price)} → {formatINR(r.end_price)}
                      </div>
                    </div>
                    <ReturnValue value={r.return_pct} className="shrink-0 font-medium" />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
