import { cn } from "@/lib/utils";

export type ChartPeriod = "1Y" | "3Y" | "5Y" | "All" | "Custom";
export const CHART_PERIODS: ChartPeriod[] = ["1Y", "3Y", "5Y", "All", "Custom"];

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  label,
  disabled = [],
}: {
  value: T | null;
  options: { v: T; l: string }[];
  onChange: (v: T) => void;
  label: string;
  disabled?: T[];
}) {
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className="inline-flex rounded-md border border-border bg-background p-0.5"
    >
      {options.map((o) => (
        <button
          key={o.v}
          type="button"
          role="radio"
          aria-checked={value === o.v}
          disabled={disabled.includes(o.v)}
          onClick={() => onChange(o.v)}
          className={cn(
            "rounded-sm px-2.5 py-1 font-mono text-xs transition-colors disabled:cursor-not-allowed disabled:opacity-40",
            value === o.v
              ? "bg-primary text-primary-foreground"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {o.l}
        </button>
      ))}
    </div>
  );
}

/** Period preset selector. `value` is null while the user has zoomed/panned away from a preset. */
export function ChartRangeSelector({
  value,
  onChange,
}: {
  value: ChartPeriod | null;
  onChange: (p: ChartPeriod) => void;
}) {
  return (
    <Segmented
      label="Chart period"
      value={value}
      onChange={onChange}
      options={CHART_PERIODS.map((p) => ({ v: p, l: p }))}
    />
  );
}
