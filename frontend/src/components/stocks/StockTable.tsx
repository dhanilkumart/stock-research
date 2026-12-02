import { useMemo, useState } from "react";
import type { SortDirection, StockListItem } from "@/types/stock";
import type { StockSortKey } from "@/lib/stock-filters";
import { Button } from "@/components/ui/button";
import { StockRow } from "./StockRow";
import { StockTableHeader, StockTableSkeleton } from "./StockTableHeader";
import { EmptyState } from "./EmptyState";
import { useStockModal } from "./StockModalContext";

interface Props {
  rows: StockListItem[];
  loading?: boolean;
  sortKey: StockSortKey;
  sortDir: SortDirection;
  onSort: (k: StockSortKey) => void;
  page: number;
  onPageChange: (p: number) => void;
  pageSize?: number;
  onReset?: () => void;
}

function pageList(cur: number, total: number): (number | "…")[] {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const s = new Set([1, total, cur - 1, cur, cur + 1]);
  const arr = [...s].filter((n) => n >= 1 && n <= total).sort((a, b) => a - b);
  const out: (number | "…")[] = [];
  arr.forEach((n, i) => {
    if (i && n - arr[i - 1]! > 1) out.push("…");
    out.push(n);
  });
  return out;
}

/** Paginated stock table (Dashboard). */
export function StockTable({
  rows,
  loading,
  sortKey,
  sortDir,
  onSort,
  page,
  onPageChange,
  pageSize = 100,
  onReset,
}: Props) {
  const { openStock } = useStockModal();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const pageRows = useMemo(
    () => rows.slice((page - 1) * pageSize, page * pageSize),
    [rows, page, pageSize],
  );
  const selOnPage = pageRows.filter((r) => selected.has(r.id)).length;

  const toggle = (id: string) =>
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(id)) {
        n.delete(id);
      } else {
        n.add(id);
      }
      return n;
    });
  const toggleAll = () =>
    setSelected((s) => {
      const n = new Set(s);
      if (selOnPage === pageRows.length) pageRows.forEach((r) => n.delete(r.id));
      else pageRows.forEach((r) => n.add(r.id));
      return n;
    });

  const from = rows.length ? (page - 1) * pageSize + 1 : 0;
  const to = Math.min(page * pageSize, rows.length);

  return (
    <div className="overflow-hidden rounded-md border border-border bg-surface">
      {selected.size > 0 && (
        <div className="flex items-center justify-between border-b border-border bg-primary/10 px-3 py-1.5 text-xs">
          <span>
            <span className="font-mono">{selected.size}</span> selected
          </span>
          <Button
            variant="ghost"
            size="sm"
            className="h-6 text-xs"
            onClick={() => setSelected(new Set())}
          >
            Clear selection
          </Button>
        </div>
      )}
      <div role="table" aria-label="Stocks" aria-rowcount={rows.length} className="overflow-x-auto">
        <div className="min-w-full md:min-w-[960px]">
          <StockTableHeader
            sortKey={sortKey}
            sortDir={sortDir}
            onSort={onSort}
            allSelected={
              selOnPage === 0 ? false : selOnPage === pageRows.length ? true : "indeterminate"
            }
            onToggleAll={toggleAll}
          />
          {loading ? (
            <StockTableSkeleton />
          ) : pageRows.length === 0 ? (
            <EmptyState onReset={onReset} />
          ) : (
            <div role="rowgroup">
              {pageRows.map((s) => (
                <StockRow
                  key={s.id}
                  stock={s}
                  selected={selected.has(s.id)}
                  onToggleSelect={toggle}
                  onOpen={openStock}
                />
              ))}
            </div>
          )}
        </div>
      </div>
      <nav
        aria-label="Pagination"
        className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-3 py-2 text-xs text-muted-foreground"
      >
        <span>
          Showing{" "}
          <span className="font-mono text-foreground">
            {from}–{to}
          </span>{" "}
          of <span className="font-mono text-foreground">{rows.length}</span>
        </span>
        <div className="flex items-center gap-1">
          <Button
            variant="ghost"
            size="sm"
            className="h-7 text-xs"
            disabled={page <= 1}
            onClick={() => onPageChange(page - 1)}
          >
            Previous
          </Button>
          {pageList(page, totalPages).map((p, i) =>
            p === "…" ? (
              <span key={`e${i}`} className="px-1">
                …
              </span>
            ) : (
              <Button
                key={p}
                size="sm"
                variant={p === page ? "default" : "ghost"}
                aria-current={p === page ? "page" : undefined}
                className="h-7 min-w-7 px-2 font-mono text-xs"
                onClick={() => onPageChange(p)}
              >
                {p}
              </Button>
            ),
          )}
          <Button
            variant="ghost"
            size="sm"
            className="h-7 text-xs"
            disabled={page >= totalPages}
            onClick={() => onPageChange(page + 1)}
          >
            Next
          </Button>
        </div>
      </nav>
    </div>
  );
}
