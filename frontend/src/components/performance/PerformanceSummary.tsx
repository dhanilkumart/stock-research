import type { PerformanceResult } from "@/types/stock";
import { ReturnValue } from "@/components/stocks/StockBits";

/** Result count + average + median return for a performance screen. */
export function PerformanceSummary({
  results,
  loading,
}: {
  results: PerformanceResult[] | null;
  loading?: boolean;
}) {
  const n = results?.length ?? 0;
  const avg = n ? results!.reduce((a, r) => a + r.return_pct, 0) / n : null;
  const median = n
    ? [...results!].sort((a, b) => a.return_pct - b.return_pct)[Math.floor(n / 2)]!.return_pct
    : null;
  return (
    <div className="mb-2 mt-5 flex flex-wrap items-baseline gap-x-6 gap-y-1">
      <h2 className="text-sm font-semibold">Results</h2>
      {results && !loading && (
        <>
          <span className="text-xs text-muted-foreground">
            <span className="font-mono text-foreground">{n}</span> matches
          </span>
          <span className="text-xs text-muted-foreground">
            Avg <ReturnValue value={avg} />
          </span>
          <span className="text-xs text-muted-foreground">
            Median <ReturnValue value={median} />
          </span>
        </>
      )}
    </div>
  );
}
