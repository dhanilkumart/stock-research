import type { SortDirection } from "@/types/stock";
import type { StockSortKey } from "@/lib/stock-filters";
import { Checkbox } from "@/components/ui/checkbox";
import { SortHeader } from "./StockBits";

interface Props {
  sortKey: StockSortKey;
  sortDir: SortDirection;
  onSort: (k: StockSortKey) => void;
  allSelected?: boolean | "indeterminate";
  onToggleAll?: () => void;
  selectable?: boolean;
}

export function StockTableHeader({
  sortKey,
  sortDir,
  onSort,
  allSelected,
  onToggleAll,
  selectable = true,
}: Props) {
  const h = (k: StockSortKey, label: string, align?: "right") => (
    <div
      role="columnheader"
      className={k === "industry" ? "pl-6" : k === "listing_status" ? "pl-4" : undefined}
    >
      <SortHeader
        label={label}
        active={sortKey === k}
        dir={sortDir}
        onClick={() => onSort(k)}
        align={align}
      />
    </div>
  );
  return (
    <div
      role="row"
      className="sticky top-0 z-10 hidden h-9 border-b border-border bg-surface-raised px-3 md:grid grid-stock"
    >
      <div role="columnheader" className="flex items-center">
        {selectable && (
          <Checkbox
            checked={allSelected ?? false}
            onCheckedChange={() => onToggleAll?.()}
            aria-label="Select all rows on this page"
          />
        )}
      </div>
      {h("canonical_name", "Company")}
      {h("nse_symbol", "NSE Symbol")}
      {h("latest_price", "Latest Price", "right")}
      {h("industry", "Industry")}
      {h("return_1y", "1Y Perf.", "right")}
      {h("listing_status", "Status")}
    </div>
  );
}

export function StockTableSkeleton({ rows = 12 }: { rows?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading stocks">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="flex h-11 items-center gap-4 border-b border-border/70 px-3">
          <div className="h-3 w-4 animate-pulse rounded bg-muted" />
          <div
            className="h-3 animate-pulse rounded bg-muted"
            style={{ width: `${30 + ((i * 37) % 25)}%` }}
          />
          <div className="ml-auto h-3 w-20 animate-pulse rounded bg-muted" />
          <div className="h-3 w-16 animate-pulse rounded bg-muted" />
        </div>
      ))}
    </div>
  );
}
