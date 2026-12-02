import { LineChart } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";

/** Reusable loading/empty/error states. Table states live with their tables; re-exported here. */
export { EmptyState, ErrorState } from "@/components/stocks/EmptyState";
export { StockTableSkeleton as TableLoading } from "@/components/stocks/StockTableHeader";

export function ChartLoading() {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading chart">
      <Skeleton className="h-8 w-72" />
      <Skeleton className="h-72 w-full" />
      <Skeleton className="h-14 w-full" />
    </div>
  );
}

export function ChartEmpty({
  message = "No historical price data available for this stock.",
}: {
  message?: string;
}) {
  return (
    <div className="flex h-full min-h-40 flex-col items-center justify-center gap-2 text-sm text-muted-foreground">
      <LineChart className="size-6" aria-hidden />
      {message}
    </div>
  );
}
