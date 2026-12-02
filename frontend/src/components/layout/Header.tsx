import { useEffect, useMemo, useState } from "react";
import { Link } from "@tanstack/react-router";
import { BarChart3, Search } from "lucide-react";
import { Input } from "@/components/ui/input";
import { useStockModal } from "@/components/stocks/StockModalContext";
import { fetchDateBounds } from "@/data/stock-data-source";
import { matchesQuery } from "@/lib/stock-filters";
import { formatDate, formatINR } from "@/lib/format";
import { useStockList } from "@/hooks/use-stock-list";
import { NAV } from "./nav";

function GlobalSearch() {
  const { openStock } = useStockModal();
  const { all } = useStockList();
  const [q, setQ] = useState("");
  const [focus, setFocus] = useState(false);
  const matches = useMemo(
    () => (q.trim().length < 1 ? [] : (all ?? []).filter((s) => matchesQuery(s, q)).slice(0, 8)),
    [q, all],
  );
  return (
    <div className="relative w-full max-w-md">
      <Search
        className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground"
        aria-hidden
      />
      <Input
        role="combobox"
        aria-expanded={focus && matches.length > 0}
        aria-controls="global-search-list"
        aria-label="Search all stocks"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        onFocus={() => setFocus(true)}
        onBlur={() => setTimeout(() => setFocus(false), 150)}
        placeholder="Search stocks…"
        className="h-8 bg-background pl-8 text-sm"
      />
      <kbd className="pointer-events-none absolute right-2 top-1/2 hidden -translate-y-1/2 rounded border border-border px-1 font-mono text-[10px] text-muted-foreground sm:block">
        NSE / BSE
      </kbd>
      {focus && matches.length > 0 && (
        <ul
          id="global-search-list"
          role="listbox"
          className="absolute left-0 right-0 top-9 z-50 overflow-hidden rounded-md border border-border bg-popover shadow-xl"
        >
          {matches.map((s) => (
            <li key={s.id} role="option" aria-selected={false}>
              <button
                type="button"
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  openStock(s);
                  setQ("");
                  setFocus(false);
                }}
                className="flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-accent focus-visible:bg-accent"
              >
                <span className="min-w-0">
                  <span className="block truncate">{s.canonical_name}</span>
                  <span className="font-mono text-xs text-primary">{s.nse_symbol}</span>{" "}
                  <span className="font-mono text-xs text-muted-foreground">{s.bse_code}</span>
                </span>
                <span className="font-mono text-xs tabular">{formatINR(s.latest_price)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function Header() {
  const [latest, setLatest] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    fetchDateBounds()
      .then((d) => {
        if (active) setLatest(d.latest);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-background/95 backdrop-blur">
      <div className="flex h-12 items-center gap-4 px-4">
        <Link to="/" className="flex shrink-0 items-center gap-2 font-semibold tracking-tight">
          <span className="grid size-6 place-items-center rounded-sm bg-primary text-primary-foreground">
            <BarChart3 className="size-3.5" />
          </span>
          <span className="hidden sm:inline">Kosha</span>
          <span className="hidden text-xs font-normal text-muted-foreground lg:inline">
            Equity Research
          </span>
        </Link>
        <GlobalSearch />
        <div className="ml-auto hidden items-center gap-2 text-xs text-muted-foreground md:flex">
          <span className="size-1.5 rounded-full bg-positive" aria-hidden />
          EOD data as of <span className="font-mono text-foreground">{formatDate(latest)}</span>
        </div>
      </div>
      <nav
        aria-label="Primary"
        className="flex gap-1 overflow-x-auto border-t border-border px-2 md:hidden"
      >
        {NAV.map((n) => (
          <Link
            key={n.to}
            to={n.to}
            activeOptions={{ exact: true }}
            className="whitespace-nowrap px-3 py-2 text-sm text-muted-foreground"
            activeProps={{ className: "text-primary border-b-2 border-primary" }}
          >
            {n.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
