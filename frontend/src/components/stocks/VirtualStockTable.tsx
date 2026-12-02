import { useRef, useState } from "react";
import type { SortDirection, StockListItem } from "@/types/stock";
import type { StockSortKey } from "@/lib/stock-filters";
import { useIsMobile } from "@/hooks/use-mobile";
import { StockRow } from "./StockRow";
import { StockTableHeader, StockTableSkeleton } from "./StockTableHeader";
import { EmptyState } from "./EmptyState";
import { useStockModal } from "./StockModalContext";

/**
 * Continuous stock list with windowed rendering: only visible rows (+ overscan)
 * are mounted, so it scales to thousands of stocks.
 */
export function VirtualStockTable({
  rows,
  loading,
  sortKey,
  sortDir,
  onSort,
  onReset,
}: {
  rows: StockListItem[];
  loading?: boolean;
  sortKey: StockSortKey;
  sortDir: SortDirection;
  onSort: (k: StockSortKey) => void;
  onReset?: () => void;
}) {
  const { openStock } = useStockModal();
  const isMobile = useIsMobile();
  const rowH = isMobile ? 61 : 45;
  const ref = useRef<HTMLDivElement>(null);
  const [scrollTop, setScrollTop] = useState(0);
  const viewport = 900;
  const overscan = 8;
  const start = Math.max(0, Math.floor(scrollTop / rowH) - overscan);
  const end = Math.min(rows.length, Math.ceil((scrollTop + viewport) / rowH) + overscan);

  return (
    <div className="overflow-hidden rounded-md border border-border bg-surface">
      <div
        ref={ref}
        role="table"
        aria-label="All stocks"
        aria-rowcount={rows.length}
        onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}
        className="h-[calc(100vh-15rem)] min-h-96 overflow-auto"
      >
        <div className="min-w-full md:min-w-[960px]">
          <StockTableHeader
            sortKey={sortKey}
            sortDir={sortDir}
            onSort={onSort}
            selectable={false}
          />
          {loading ? (
            <StockTableSkeleton rows={16} />
          ) : rows.length === 0 ? (
            <EmptyState onReset={onReset} />
          ) : (
            <div role="rowgroup" style={{ height: rows.length * rowH, position: "relative" }}>
              {rows.slice(start, end).map((s, i) => (
                <StockRow
                  key={s.id}
                  stock={s}
                  selectable={false}
                  onOpen={openStock}
                  style={{ position: "absolute", top: (start + i) * rowH, left: 0, right: 0 }}
                />
              ))}
            </div>
          )}
        </div>
      </div>
      <div className="border-t border-border px-3 py-2 text-xs text-muted-foreground">
        <span className="font-mono text-foreground">{rows.length}</span> stocks · continuous list
      </div>
    </div>
  );
}
