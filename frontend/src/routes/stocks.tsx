import { createFileRoute } from "@tanstack/react-router";
import { PageHeader } from "@/components/layout/PageHeader";
import { VirtualStockTable } from "@/components/stocks/VirtualStockTable";
import { StockFilters } from "@/components/stocks/StockFilters";
import { StockSearch } from "@/components/stocks/StockSearch";
import { ErrorState } from "@/components/stocks/EmptyState";
import { useStockList } from "@/hooks/use-stock-list";
import { EMPTY_FILTERS } from "@/lib/stock-filters";

export const Route = createFileRoute("/stocks")({
  head: () => ({
    meta: [
      { title: "All Stocks — Kosha" },
      {
        name: "description",
        content: "Browse the complete list of Indian listed stocks by industry, status and price.",
      },
      { property: "og:title", content: "All Stocks — Kosha" },
      {
        property: "og:description",
        content: "Browse the complete list of Indian listed stocks by industry, status and price.",
      },
    ],
  }),
  component: AllStocks,
});

function AllStocks() {
  const list = useStockList();
  return (
    <>
      <PageHeader title="All Stocks" description="Browse the complete available stock list." />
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
        <VirtualStockTable
          rows={list.rows}
          loading={list.loading}
          sortKey={list.sortKey}
          sortDir={list.sortDir}
          onSort={list.onSort}
          onReset={() => list.setFilters(EMPTY_FILTERS)}
        />
      )}
    </>
  );
}
