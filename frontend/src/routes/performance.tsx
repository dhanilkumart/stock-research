import { createFileRoute } from "@tanstack/react-router";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import type { PerformanceFilter, PerformanceResult } from "@/types/stock";
import { PageHeader } from "@/components/layout/PageHeader";
import { PerformanceFilters } from "@/components/performance/PerformanceFilters";
import { PerformanceResults } from "@/components/performance/PerformanceResults";
import { PerformanceSummary } from "@/components/performance/PerformanceSummary";
import { fetchDateBounds, fetchPerformanceScreen } from "@/data/stock-data-source";
import { useStockList } from "@/hooks/use-stock-list";
import { EmptyState, ErrorState, ChartLoading } from "@/components/states/States";
import { uniqueIndustries } from "@/lib/stock-filters";
import { yearsBefore } from "@/lib/performance";
import { useStockRefresh } from "@/hooks/use-stock-refresh";

export const Route = createFileRoute("/performance")({
  head: () => ({
    meta: [
      { title: "Historical Performance Screener — Kosha" },
      {
        name: "description",
        content: "Find Indian stocks that gained or lost a given percentage between any two dates.",
      },
      { property: "og:title", content: "Historical Performance Screener — Kosha" },
      {
        property: "og:description",
        content: "Find Indian stocks that gained or lost a given percentage between any two dates.",
      },
    ],
  }),
  component: PerformancePage,
});

function PerformancePage() {
  const list = useStockList();
  const refresh = useStockRefresh();
  const [retry, setRetry] = useState(0);
  const [bounds, setBounds] = useState<{ first: string | null; latest: string | null } | null>(
    null,
  );
  const [boundsError, setBoundsError] = useState(false);
  useEffect(() => {
    let active = true;
    setBoundsError(false);
    fetchDateBounds()
      .then((d) => {
        if (active) setBounds(d);
      })
      .catch(() => {
        if (active) setBoundsError(true);
      });
    return () => {
      active = false;
    };
  }, [refresh, retry]);
  if (boundsError || list.error)
    return (
      <ErrorState
        message="Couldn't load performance data."
        onRetry={() => {
          setRetry((v) => v + 1);
          list.reload();
        }}
      />
    );
  if (!bounds || list.loading) return <ChartLoading />;
  if (!bounds.first || !bounds.latest)
    return (
      <>
        <PageHeader
          title="Historical Performance"
          description="Screen stocks by percentage gain or loss between two trading days."
        />
        <EmptyState
          title="No historical prices available"
          description="Populate daily_prices with real records to screen performance."
        />
      </>
    );
  return (
    <PerformanceScreen first={bounds.first} latest={bounds.latest} industries={list.industries} />
  );
}

function PerformanceScreen({
  first,
  latest,
  industries,
}: {
  first: string;
  latest: string;
  industries: string[];
}) {
  const initial: PerformanceFilter = useMemo(
    () => ({
      from: yearsBefore(latest, 3) < first ? first : yearsBefore(latest, 3),
      to: latest,
      operator: "gt",
      value: 20,
      value2: null,
      industry: "all",
      listing_status: "all",
      min_price: null,
      max_price: null,
    }),
    [first, latest],
  );
  const [results, setResults] = useState<PerformanceResult[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [formKey, setFormKey] = useState(0);
  const [error, setError] = useState(false);
  const request = useRef(0);
  const invalidate = useCallback(() => {
    request.current++;
  }, []);
  const refresh = useStockRefresh();
  const selected = useRef(initial);
  const previousDefault = useRef(initial);

  const run = (q: PerformanceFilter, notify = true) => {
    selected.current = q;
    const token = ++request.current;
    setLoading(true);
    setError(false);
    fetchPerformanceScreen(q)
      .then((r) => {
        if (token !== request.current) return;
        setResults(r);
        setLoading(false);
        if (notify) toast.success(`${r.length} stocks matched`);
      })
      .catch(() => {
        if (token === request.current) {
          setError(true);
          setLoading(false);
        }
      });
  };
  useEffect(() => {
    const query = selected.current === previousDefault.current ? initial : selected.current;
    previousDefault.current = initial;
    run(query, false);
    return () => {
      invalidate();
    };
  }, [refresh, initial, invalidate]);

  return (
    <>
      <PageHeader
        title="Historical Performance"
        description="Screen stocks by percentage gain or loss between two trading days."
      />
      <PerformanceFilters
        key={formKey}
        initial={initial}
        latestDate={latest}
        firstDate={first}
        industries={industries}
        onApply={(q) => run(q)}
        onReset={() => run(initial, false)}
        applying={loading}
      />
      <p className="mt-3 text-[11px] text-muted-foreground">
        Historical returns use unadjusted closing prices; splits and bonuses are not accounted for.
      </p>
      {error ? (
        <ErrorState message="Couldn't screen historical performance. Check the selected dates and connection." />
      ) : (
        <>
          <PerformanceSummary results={results} loading={loading} />
          <PerformanceResults
            results={results}
            loading={loading}
            onReset={() => {
              setFormKey((k) => k + 1);
              run(initial, false);
            }}
          />
        </>
      )}
    </>
  );
}
