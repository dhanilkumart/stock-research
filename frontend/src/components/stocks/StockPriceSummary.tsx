import type { DailyPrice } from "@/types/stock";
import { formatDate, formatINR, formatVolume } from "@/lib/format";

export function StockPriceSummary({ bar }: { bar: DailyPrice }) {
  const cells: [string, string][] = [
    ["Open", formatINR(bar.open)],
    ["High", formatINR(bar.high)],
    ["Low", formatINR(bar.low)],
    ["Close", formatINR(bar.close)],
    ["Volume", formatVolume(bar.volume)],
  ];
  return (
    <div>
      <div className="mb-1.5 text-xs text-muted-foreground">EOD · {formatDate(bar.trade_date)}</div>
      <dl className="grid grid-cols-3 gap-px overflow-hidden rounded-md border border-border bg-border sm:grid-cols-5">
        {cells.map(([k, v]) => (
          <div key={k} className="bg-background px-3 py-2">
            <dt className="text-[11px] uppercase tracking-wider text-muted-foreground">{k}</dt>
            <dd className="font-mono text-sm tabular">{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
