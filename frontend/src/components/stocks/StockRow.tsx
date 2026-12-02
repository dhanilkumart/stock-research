import { memo } from "react";
import type { StockListItem } from "@/types/stock";
import { Checkbox } from "@/components/ui/checkbox";
import { formatINR } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ReturnValue, StatusBadge } from "./StockBits";

interface Props {
  stock: StockListItem;
  selected?: boolean;
  selectable?: boolean;
  onToggleSelect?: (id: string) => void;
  onOpen: (s: StockListItem) => void;
  style?: React.CSSProperties;
}

export const StockRow = memo(function StockRow({
  stock,
  selected,
  selectable = true,
  onToggleSelect,
  onOpen,
  style,
}: Props) {
  const open = () => onOpen(stock);
  return (
    <div
      role="row"
      tabIndex={0}
      aria-selected={selected}
      onClick={open}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          open();
        }
      }}
      style={style}
      className={cn(
        "cursor-pointer border-b border-border/70 text-sm transition-colors hover:bg-accent/60 focus-visible:bg-accent/60 focus-visible:outline-none",
        selected && "bg-primary/[0.06]",
      )}
    >
      {/* Desktop */}
      <div className="hidden h-11 px-3 md:grid grid-stock">
        <div role="cell" onClick={(e) => e.stopPropagation()} className="flex items-center">
          {selectable && (
            <Checkbox
              checked={!!selected}
              onCheckedChange={() => onToggleSelect?.(stock.id)}
              aria-label={`Select ${stock.canonical_name}`}
            />
          )}
        </div>
        <div role="cell" className="truncate pr-3 font-medium">
          {stock.canonical_name}
        </div>
        <div role="cell" className="font-mono text-xs text-primary">
          {stock.nse_symbol}
        </div>
        <div role="cell" className="text-right font-mono tabular">
          {formatINR(stock.latest_price)}
        </div>
        <div role="cell" className="truncate pl-6 text-muted-foreground">
          {stock.industry ?? "—"}
        </div>
        <div role="cell" className="text-right">
          <ReturnValue value={stock.return_1y} />
        </div>
        <div role="cell" className="pl-4">
          <StatusBadge status={stock.listing_status} />
        </div>
      </div>
      {/* Mobile */}
      <div className="flex h-[60px] items-center justify-between gap-3 px-3 md:hidden">
        <div className="min-w-0">
          <div className="truncate font-medium">{stock.canonical_name}</div>
          <div className="mt-0.5 flex items-center gap-2 text-xs text-muted-foreground">
            <span className="font-mono text-primary">{stock.nse_symbol}</span>
            <span className="truncate">{stock.industry ?? "—"}</span>
          </div>
        </div>
        <div className="shrink-0 text-right">
          <div className="font-mono tabular">{formatINR(stock.latest_price)}</div>
          <ReturnValue value={stock.return_1y} className="text-xs" />
        </div>
      </div>
    </div>
  );
});
