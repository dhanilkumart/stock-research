import { useCallback, useEffect, useRef, useState } from "react";
import { Info } from "lucide-react";
import type {
  DailyPrice,
  QVTAnalysis as QVTData,
  StockListItem,
  SWOTAnalysis as SWOTData,
} from "@/types/stock";
import { Dialog, DialogContent } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchPriceHistory,
  fetchQvt,
  fetchSwot,
  subscribeStockDataChanges,
} from "@/data/stock-data-source";
import { StockPriceChart } from "@/components/charts/StockPriceChart";
import { QVTAnalysis } from "@/components/analysis/QVTAnalysis";
import { SWOTAnalysis } from "@/components/analysis/SWOTAnalysis";
import { ChartLoading, ChartEmpty, ErrorState } from "@/components/states/States";
import { StockHeader } from "./StockHeader";
import { StockPriceSummary } from "./StockPriceSummary";
import { StockPerformanceSummary } from "./StockPerformanceSummary";
import { HistoricalCollection } from "./HistoricalCollection";

export function StockDetailModal({
  stock,
  open,
  onOpenChange,
}: {
  stock: StockListItem | null;
  open: boolean;
  onOpenChange: (o: boolean) => void;
}) {
  const [history, setHistory] = useState<DailyPrice[] | null>(null);
  const [qvt, setQvt] = useState<QVTData | null | undefined>(undefined);
  const [swot, setSwot] = useState<SWOTData | null | undefined>(undefined);
  const request = useRef(0);
  const [qvtError, setQvtError] = useState(false);
  const [swotError, setSwotError] = useState(false);
  const [error, setError] = useState(false);
  const [hover, setHover] = useState<DailyPrice | null>(null);
  const stockId = stock?.id;
  const invalidate = useCallback(() => {
    request.current++;
  }, []);

  const load = useCallback((id: string, background = false) => {
    const token = ++request.current;
    if (!background) {
      setHistory(null);
      setQvt(undefined);
      setSwot(undefined);
    }
    setError(false);
    setQvtError(false);
    setSwotError(false);
    setHover(null);
    fetchPriceHistory(id)
      .then((value) => {
        if (token === request.current) setHistory(value);
      })
      .catch(() => {
        if (token === request.current) setError(true);
      });
    fetchQvt(id)
      .then((value) => {
        if (token === request.current) setQvt(value);
      })
      .catch(() => {
        if (token === request.current) setQvtError(true);
      });
    fetchSwot(id)
      .then((value) => {
        if (token === request.current) setSwot(value);
      })
      .catch(() => {
        if (token === request.current) setSwotError(true);
      });
  }, []);
  // History loads only when the modal opens for a stock.
  useEffect(() => {
    if (open && stockId) load(stockId);
    const unsubscribe = subscribeStockDataChanges((id) => {
      if (open && id === stockId) load(id, true);
    });
    return () => {
      invalidate();
      unsubscribe();
    };
  }, [open, stockId, load, invalidate]);

  if (!stock) return null;
  const latest = history?.[history.length - 1];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="flex max-h-[92vh] max-w-5xl flex-col gap-0 overflow-hidden border-border bg-card p-0 sm:max-w-5xl">
        <StockHeader stock={stock} />
        <Tabs defaultValue="price" className="flex min-h-0 flex-1 flex-col">
          <TabsList className="mx-5 mt-3 w-fit">
            <TabsTrigger value="price">Price History</TabsTrigger>
            <TabsTrigger value="qvt">QVT Analysis</TabsTrigger>
            <TabsTrigger value="swot">SWOT</TabsTrigger>
          </TabsList>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-5 pt-4">
            <TabsContent value="price" className="mt-0 space-y-4">
              <HistoricalCollection stock={stock} />
              {error ? (
                <ErrorState message="Couldn't load price history." onRetry={() => load(stock.id)} />
              ) : !history ? (
                <ChartLoading />
              ) : (
                <>
                  <StockPriceChart key={stock.id} data={history} onHover={setHover} />
                  {latest && <StockPriceSummary bar={hover ?? latest} />}
                  <StockPerformanceSummary data={history} />
                </>
              )}
              <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                <Info className="size-3" aria-hidden /> Historical prices are based on unadjusted
                EOD data.
              </p>
            </TabsContent>
            <TabsContent value="qvt" className="mt-0">
              {qvtError ? (
                <ErrorState message="Couldn't load QVT analysis." onRetry={() => load(stock.id)} />
              ) : qvt === undefined ? (
                <Skeleton className="h-44 w-full" />
              ) : qvt ? (
                <QVTAnalysis data={qvt} />
              ) : (
                <ChartEmpty message="No QVT analysis available for this stock." />
              )}
            </TabsContent>
            <TabsContent value="swot" className="mt-0">
              {swotError ? (
                <ErrorState message="Couldn't load SWOT analysis." onRetry={() => load(stock.id)} />
              ) : swot === undefined ? (
                <Skeleton className="h-64 w-full" />
              ) : swot ? (
                <SWOTAnalysis data={swot} />
              ) : (
                <ChartEmpty message="No SWOT analysis available for this stock." />
              )}
            </TabsContent>
          </div>
        </Tabs>
      </DialogContent>
    </Dialog>
  );
}
