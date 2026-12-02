import type { DailyPrice } from "@/types/stock";
import { calcReturn, yearsBefore } from "@/lib/performance";
import { ReturnValue } from "./StockBits";

/** Calendar-year returns from available daily closes; unadjusted prices. */
export function StockPerformanceSummary({ data }: { data: DailyPrice[] }) {
  const last = data.length - 1;
  const r = (years: number) => {
    const i = last - years * 252;
    return i >= 0 ? calcReturn(data[i]!.close, data[last]!.close) : null;
  };
  const items: [string, number | null][] = [
    ["1 Year", r(1)],
    ["3 Years", r(3)],
    ["5 Years", r(5)],
  ];
  return (
    <div className="grid grid-cols-3 gap-2">
      {items.map(([k, v]) => (
        <div key={k} className="rounded-md border border-border bg-background px-3 py-2">
          <div className="text-[11px] uppercase tracking-wider text-muted-foreground">{k}</div>
          <ReturnValue value={v} className="text-base font-semibold" />
        </div>
      ))}
    </div>
  );
}
