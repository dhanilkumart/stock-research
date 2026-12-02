import type { StockListItem } from "@/types/stock";
import { DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { formatDate, formatINR } from "@/lib/format";
import { ReturnValue, StatusBadge } from "./StockBits";

/** Stock identity + latest price. Rendered inside a Dialog (uses DialogTitle for a11y). */
export function StockHeader({ stock }: { stock: StockListItem }) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border px-5 py-4 pr-12">
      <div className="min-w-0">
        <DialogTitle className="text-lg font-semibold tracking-tight">
          {stock.canonical_name}
        </DialogTitle>
        <DialogDescription asChild>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            <span>
              NSE: <span className="font-mono text-primary">{stock.nse_symbol || "—"}</span>
            </span>
            <span>
              BSE: <span className="font-mono">{stock.bse_code || "—"}</span>
            </span>
            <span>
              ISIN: <span className="font-mono">{stock.isin || "—"}</span>
            </span>
            <span>{stock.industry ?? "Industry unavailable"}</span>
            <StatusBadge status={stock.listing_status} />
          </div>
        </DialogDescription>
      </div>
      <div className="text-right">
        <div className="font-mono text-2xl font-semibold tabular">
          {formatINR(stock.latest_price)}
        </div>
        <div className="text-xs text-muted-foreground">
          <ReturnValue value={stock.return_1y} /> 1Y · {formatDate(stock.latest_trade_date)}
        </div>
      </div>
    </header>
  );
}
