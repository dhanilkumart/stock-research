import type { MarketStats as Stats } from "@/types/stock";

function Stat({ label, value, tone }: { label: string; value: number | null; tone?: string }) {
  return (
    <div className="px-4 py-2">
      <div className="text-[11px] uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className={`font-mono text-lg font-semibold tabular ${tone ?? ""}`}>{value ?? "—"}</div>
    </div>
  );
}

/** Pass `null` while loading. Values come from `computeMarketStats` (mock) or a real query later. */
export function MarketStats({ stats }: { stats: Stats | null }) {
  return (
    <div className="mb-4 grid grid-cols-2 divide-x divide-border rounded-md border border-border bg-surface sm:grid-cols-5">
      <Stat label="Universe" value={stats?.universe ?? null} />
      <Stat label="Active" value={stats?.active ?? null} />
      <Stat label="Industries" value={stats?.industries ?? null} />
      <Stat label="Up 1Y" value={stats?.up_1y ?? null} tone="text-positive" />
      <Stat label="Down 1Y" value={stats?.down_1y ?? null} tone="text-negative" />
    </div>
  );
}
