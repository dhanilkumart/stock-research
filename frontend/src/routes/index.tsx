import { createFileRoute } from "@tanstack/react-router";
import { useMemo } from "react";
import { PageHeader } from "@/components/layout/PageHeader";
import { MarketStats } from "@/components/dashboard/MarketStats";
import { DashboardStockTable } from "@/components/dashboard/DashboardStockTable";
import { useStockList } from "@/hooks/use-stock-list";
import { computeMarketStats } from "@/data/stock-data-source";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "Stock Market Dashboard — Kosha" },
      {
        name: "description",
        content:
          "Explore Indian stocks, historical price performance, industries, and market data.",
      },
      { property: "og:title", content: "Stock Market Dashboard — Kosha" },
      {
        property: "og:description",
        content:
          "Explore Indian stocks, historical price performance, industries, and market data.",
      },
    ],
  }),
  component: Dashboard,
});

function Dashboard() {
  const list = useStockList();
  const stats = useMemo(() => (list.all ? computeMarketStats(list.all) : null), [list.all]);
  return (
    <>
      <PageHeader
        title="Stock Market Dashboard"
        description="Explore Indian stocks, historical price performance, industries, and market data."
      />
      <MarketStats stats={stats} />
      <DashboardStockTable list={list} />
    </>
  );
}
