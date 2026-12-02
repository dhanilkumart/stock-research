import { useEffect, useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import type { ListingStatus, StockFilterState } from "@/types/stock";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { countActiveFilters, EMPTY_FILTERS } from "@/lib/stock-filters";

type Draft = Omit<StockFilterState, "query">;

export function FilterFields({
  draft,
  setDraft,
  industries,
  layout = "inline",
}: {
  draft: Draft;
  setDraft: (d: Draft) => void;
  industries: string[];
  layout?: "inline" | "stacked";
}) {
  const num = (v: string) => (v === "" ? null : Number(v));
  const wrap = layout === "inline" ? "flex flex-wrap items-end gap-3" : "flex flex-col gap-4";
  return (
    <div className={wrap}>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="f-industry" className="text-xs text-muted-foreground">
          Industry
        </Label>
        <Select value={draft.industry} onValueChange={(v) => setDraft({ ...draft, industry: v })}>
          <SelectTrigger id="f-industry" className="h-8 w-full min-w-52 text-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Industries</SelectItem>
            {industries.map((i) => (
              <SelectItem key={i} value={i}>
                {i}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="f-status" className="text-xs text-muted-foreground">
          Listing Status
        </Label>
        <Select
          value={draft.listing_status}
          onValueChange={(v) => setDraft({ ...draft, listing_status: v as ListingStatus | "all" })}
        >
          <SelectTrigger id="f-status" className="h-8 w-full min-w-36 text-sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="active">Active</SelectItem>
            <SelectItem value="suspended">Suspended</SelectItem>
            <SelectItem value="delisted">Delisted</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-xs text-muted-foreground">Latest Price (₹)</legend>
        <div className="flex items-center gap-1.5">
          <Input
            aria-label="Minimum price"
            type="number"
            min={0}
            placeholder="Min"
            className="h-8 w-24 font-mono text-sm"
            value={draft.min_price ?? ""}
            onChange={(e) => setDraft({ ...draft, min_price: num(e.target.value) })}
          />
          <span className="text-muted-foreground">—</span>
          <Input
            aria-label="Maximum price"
            type="number"
            min={0}
            placeholder="Max"
            className="h-8 w-24 font-mono text-sm"
            value={draft.max_price ?? ""}
            onChange={(e) => setDraft({ ...draft, max_price: num(e.target.value) })}
          />
        </div>
      </fieldset>
    </div>
  );
}

/** Inline filter bar on desktop, sheet on mobile. Applies on "Apply". */
export function StockFilters({
  value,
  onApply,
  industries,
}: {
  value: StockFilterState;
  onApply: (f: StockFilterState) => void;
  industries: string[];
}) {
  const strip = ({ query: _q, ...rest }: StockFilterState): Draft => rest;
  const [draft, setDraft] = useState<Draft>(strip(value));
  const [open, setOpen] = useState(false);
  useEffect(() => setDraft(strip(value)), [value]);
  const active = countActiveFilters(value);
  const apply = () => {
    onApply({ ...value, ...draft });
    setOpen(false);
  };
  const clear = () => {
    onApply({ ...EMPTY_FILTERS, query: value.query });
    setOpen(false);
  };

  return (
    <>
      <div className="hidden items-end gap-3 lg:flex">
        <FilterFields draft={draft} setDraft={setDraft} industries={industries} />
        <Button size="sm" onClick={apply}>
          Apply
        </Button>
        {active > 0 && (
          <Button size="sm" variant="ghost" onClick={clear}>
            <X className="size-3.5" /> Clear
          </Button>
        )}
      </div>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button variant="outline" size="sm" className="lg:hidden">
            <SlidersHorizontal className="size-3.5" /> Filters
            {active > 0 && (
              <span className="rounded-sm bg-primary px-1 text-[10px] text-primary-foreground">
                {active}
              </span>
            )}
          </Button>
        </SheetTrigger>
        <SheetContent side="right" className="w-80">
          <SheetHeader>
            <SheetTitle>Filters</SheetTitle>
          </SheetHeader>
          <div className="px-4">
            <FilterFields
              draft={draft}
              setDraft={setDraft}
              industries={industries}
              layout="stacked"
            />
            <div className="mt-6 flex gap-2">
              <Button className="flex-1" onClick={apply}>
                Apply
              </Button>
              <Button variant="outline" onClick={clear}>
                Clear
              </Button>
            </div>
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
