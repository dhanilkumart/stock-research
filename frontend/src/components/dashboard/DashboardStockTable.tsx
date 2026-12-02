import { useEffect, useState } from "react";
import { StockTable } from "@/components/stocks/StockTable";
import { StockFilters } from "@/components/stocks/StockFilters";
import { StockSearch } from "@/components/stocks/StockSearch";
import { ErrorState } from "@/components/states/States";
import { EMPTY_FILTERS } from "@/lib/stock-filters";
import type { useStockList } from "@/hooks/use-stock-list";

/** Search + filters + paginated table (100/page), driven by a `useStockList` result. */
export function DashboardStockTable({ list }: { list: ReturnType<typeof useStockList> }) {
  const [page, setPage] = useState(1);
  useEffect(() => setPage(1), [list.filters, list.sortKey, list.sortDir]);
  return (
    <>
      <div className="mb-3 flex flex-wrap items-end gap-3">
        <StockSearch
          className="w-full sm:w-80"
          value={list.filters.query}
          onChange={(query) => list.setFilters({ ...list.filters, query })}
        />
        <StockFilters value={list.filters} onApply={list.setFilters} industries={list.industries} />
      </div>
      {list.error ? (
        <ErrorState message={list.error} onRetry={list.reload} />
      ) : (
        <StockTable
          rows={list.rows}
          loading={list.loading}
          sortKey={list.sortKey}
          sortDir={list.sortDir}
          onSort={list.onSort}
          page={page}
          onPageChange={(p) => {
            setPage(p);
            window.scrollTo({ top: 0 });
          }}
          onReset={() => list.setFilters(EMPTY_FILTERS)}
        />
      )}
    </>
  );
}
