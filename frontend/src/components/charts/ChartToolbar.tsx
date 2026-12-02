import { RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ChartRangeSelector, Segmented, type ChartPeriod } from "./ChartRangeSelector";

export type ChartType = "line" | "candlestick";

export function ChartToolbar({
  period,
  onPeriod,
  type,
  onType,
  showVolume,
  onVolume,
  zoomed,
  onReset,
  resolutionLabel,
}: {
  period: ChartPeriod | null;
  onPeriod: (p: ChartPeriod) => void;
  type: ChartType;
  onType: (t: ChartType) => void;
  showVolume: boolean;
  onVolume: (v: boolean) => void;
  zoomed: boolean;
  onReset: () => void;
  resolutionLabel: string;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex items-center gap-2">
        <ChartRangeSelector value={period} onChange={onPeriod} />
        <Button
          type="button"
          variant="ghost"
          size="sm"
          className="h-7 text-xs"
          onClick={onReset}
          disabled={!zoomed}
        >
          <RotateCcw className="size-3" /> Reset Zoom
        </Button>
      </div>
      <div className="flex items-center gap-3">
        <span
          className="hidden font-mono text-[11px] text-muted-foreground sm:inline"
          aria-live="polite"
        >
          {resolutionLabel}
        </span>
        <label className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <Checkbox checked={showVolume} onCheckedChange={(v) => onVolume(!!v)} /> Volume
        </label>
        <Segmented
          label="Chart type"
          value={type}
          onChange={onType}
          options={[
            { v: "line", l: "Line" },
            { v: "candlestick", l: "Candle" },
          ]}
        />
      </div>
    </div>
  );
}
