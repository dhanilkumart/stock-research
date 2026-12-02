import type { DailyPrice } from "@/types/stock";
import { formatDate, formatINR, formatVolume } from "@/lib/format";
import { cn } from "@/lib/utils";

/** OHLCV crosshair tooltip. Works with any Recharts tooltip payload of DailyPrice. */
export function ChartTooltip({
  active,
  payload,
}: {
  active?: boolean;
  payload?: { payload: DailyPrice }[];
}) {
  if (!active || !payload?.length) return null;
  const p = payload[0]!.payload;
  const up = p.close >= p.open;
  const rows: [string, string][] = [
    ["O", formatINR(p.open)],
    ["H", formatINR(p.high)],
    ["L", formatINR(p.low)],
    ["C", formatINR(p.close)],
    ["Vol", formatVolume(p.volume)],
  ];
  return (
    <div className="min-w-40 rounded-md border border-border bg-popover px-2.5 py-2 text-xs shadow-lg">
      <div className="mb-1 font-medium">{formatDate(p.trade_date)}</div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-muted-foreground">{k}</dt>
            <dd
              className={cn(
                "text-right font-mono tabular",
                k === "C" && (up ? "text-positive" : "text-negative"),
              )}
            >
              {v}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
