import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import type { StockListItem } from "@/types/stock";
import { StockDetailModal } from "./StockDetailModal";
import { fetchStockList, subscribeStockDataChanges } from "@/data/stock-data-source";

interface Ctx {
  openStock: (s: StockListItem) => void;
}
const StockModalCtx = createContext<Ctx>({ openStock: () => {} });

export function StockModalProvider({ children }: { children: ReactNode }) {
  const [stock, setStock] = useState<StockListItem | null>(null);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    let token = 0;
    const unsubscribe = subscribeStockDataChanges((id) => {
      const current = ++token;
      fetchStockList()
        .then((rows) => {
          if (current !== token) return;
          const updated = rows.find((row) => row.id === id);
          if (updated) setStock((value) => (value?.id === id ? updated : value));
        })
        .catch(() => {
          /* Existing views expose their own reload errors. */
        });
    });
    return () => {
      token++;
      unsubscribe();
    };
  }, []);
  const openStock = useCallback((s: StockListItem) => {
    setStock(s);
    setOpen(true);
  }, []);
  return (
    <StockModalCtx.Provider value={{ openStock }}>
      {children}
      <StockDetailModal stock={stock} open={open} onOpenChange={setOpen} />
    </StockModalCtx.Provider>
  );
}

export const useStockModal = () => useContext(StockModalCtx);
