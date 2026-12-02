import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import type { ListingStatus, SortDirection } from "@/types/stock";
import { cn } from "@/lib/utils";
import { formatPct, returnTone } from "@/lib/format";

const STATUS: Record<ListingStatus, { label: string; cls: string }> = {
  active: { label: "Active", cls: "text-positive bg-positive/10 border-positive/25" },
  suspended: { label: "Suspended", cls: "text-warning bg-warning/10 border-warning/25" },
  delisted: { label: "Delisted", cls: "text-muted-foreground bg-muted border-border" },
};

export function StatusBadge({ status }: { status: ListingStatus }) {
  const s = STATUS[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 text-[11px] font-medium",
        s.cls,
      )}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden />
      {s.label}
    </span>
  );
}

export function ReturnValue({ value, className }: { value: number | null; className?: string }) {
  if (value == null) return <span className="text-muted-foreground">—</span>;
  const Icon = value > 0 ? ArrowUp : value < 0 ? ArrowDown : null;
  return (
    <span
      className={cn(
        "inline-flex items-center justify-end gap-0.5 font-mono tabular",
        returnTone(value),
        className,
      )}
    >
      {Icon && <Icon className="size-3" aria-hidden />}
      {formatPct(value)}
    </span>
  );
}

export function SortHeader({
  label,
  active,
  dir,
  onClick,
  align = "left",
}: {
  label: string;
  active: boolean;
  dir: SortDirection;
  onClick: () => void;
  align?: "left" | "right" | undefined;
}) {
  const Icon = !active ? ArrowUpDown : dir === "asc" ? ArrowUp : ArrowDown;
  return (
    <button
      type="button"
      onClick={onClick}
      aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"}
      className={cn(
        "inline-flex w-full items-center gap-1 text-[11px] font-medium uppercase tracking-wider text-muted-foreground hover:text-foreground",
        align === "right" && "justify-end",
        active && "text-foreground",
      )}
    >
      {label}
      <Icon className={cn("size-3", !active && "opacity-40")} aria-hidden />
    </button>
  );
}
