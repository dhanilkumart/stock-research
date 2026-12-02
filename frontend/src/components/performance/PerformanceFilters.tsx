import { useState } from "react";
import { RotateCcw } from "lucide-react";
import type { PerformanceFilter } from "@/types/stock";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { FilterFields } from "@/components/stocks/StockFilters";
import { yearsBefore } from "@/lib/performance";
import { cn } from "@/lib/utils";
import { ReturnFilter } from "./ReturnFilter";

const PRESETS = [
  { k: "1Y", y: 1 },
  { k: "2Y", y: 2 },
  { k: "3Y", y: 3 },
  { k: "5Y", y: 5 },
] as const;

const QUICK: { label: string; patch: Partial<PerformanceFilter> }[] = [
  { label: "Gainers > 20%", patch: { operator: "gt", value: 20, value2: null } },
  { label: "Losers < -20%", patch: { operator: "lt", value: -20, value2: null } },
  { label: "20% to 50%", patch: { operator: "between", value: 20, value2: 50 } },
  { label: "Near flat ±10%", patch: { operator: "between", value: -10, value2: 10 } },
];

export function PerformanceFilters({
  initial,
  latestDate,
  firstDate,
  industries,
  onApply,
  onReset,
  applying,
}: {
  initial: PerformanceFilter;
  latestDate: string;
  firstDate: string;
  industries: string[];
  onApply: (q: PerformanceFilter) => void;
  onReset: () => void;
  applying?: boolean;
}) {
  const [q, setQ] = useState<PerformanceFilter>(initial);
  const preset =
    PRESETS.find((p) => q.to === latestDate && q.from === yearsBefore(latestDate, p.y))?.k ??
    "Custom";

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onApply(q);
      }}
      className="rounded-md border border-border bg-surface"
      aria-label="Historical performance filters"
    >
      <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-2.5">
        <span className="mr-1 text-xs uppercase tracking-wider text-muted-foreground">Period</span>
        {PRESETS.map((p) => (
          <button
            key={p.k}
            type="button"
            aria-pressed={preset === p.k}
            onClick={() => setQ({ ...q, from: yearsBefore(latestDate, p.y), to: latestDate })}
            className={cn(
              "rounded-sm border px-2 py-0.5 font-mono text-xs",
              preset === p.k
                ? "border-primary bg-primary/15 text-primary"
                : "border-border text-muted-foreground hover:text-foreground",
            )}
          >
            {p.k.replace("Y", " Year")}
            {p.y > 1 ? "s" : ""}
          </button>
        ))}
        <span
          className={cn(
            "rounded-sm border px-2 py-0.5 font-mono text-xs",
            preset === "Custom"
              ? "border-primary bg-primary/15 text-primary"
              : "border-border text-muted-foreground",
          )}
        >
          Custom
        </span>
        <span className="ml-auto hidden text-xs text-muted-foreground md:inline">
          Return % = ((End − Start) / Start) × 100
        </span>
      </div>

      <div className="flex flex-wrap items-end gap-x-6 gap-y-4 px-4 py-4">
        <div className="flex items-end gap-2">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="p-from" className="text-xs text-muted-foreground">
              From
            </Label>
            <Input
              id="p-from"
              type="date"
              min={firstDate}
              max={q.to}
              value={q.from}
              onChange={(e) => setQ({ ...q, from: e.target.value })}
              className="h-8 w-40 font-mono text-sm"
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="p-to" className="text-xs text-muted-foreground">
              To
            </Label>
            <Input
              id="p-to"
              type="date"
              min={q.from}
              max={latestDate}
              value={q.to}
              onChange={(e) => setQ({ ...q, to: e.target.value })}
              className="h-8 w-40 font-mono text-sm"
            />
          </div>
        </div>
        <ReturnFilter
          operator={q.operator}
          value={q.value}
          value2={q.value2}
          onChange={(p) => setQ({ ...q, ...p })}
        />
        <div className="hidden h-10 w-px bg-border xl:block" aria-hidden />
        <FilterFields
          draft={{
            industry: q.industry,
            listing_status: q.listing_status,
            min_price: q.min_price,
            max_price: q.max_price,
          }}
          setDraft={(d) => setQ({ ...q, ...d })}
          industries={industries}
        />
      </div>

      <div className="flex flex-wrap items-center gap-2 border-t border-border px-4 py-2.5">
        <span className="text-xs text-muted-foreground">Quick:</span>
        {QUICK.map((x) => (
          <button
            key={x.label}
            type="button"
            onClick={() => setQ({ ...q, ...x.patch })}
            className="rounded-sm border border-border px-2 py-0.5 text-xs text-muted-foreground hover:border-primary/50 hover:text-foreground"
          >
            {x.label}
          </button>
        ))}
        <div className="ml-auto flex gap-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              setQ(initial);
              onReset();
            }}
          >
            <RotateCcw className="size-3.5" /> Reset
          </Button>
          <Button type="submit" size="sm" disabled={applying}>
            {applying ? "Screening…" : "Apply Filters"}
          </Button>
        </div>
      </div>
    </form>
  );
}
