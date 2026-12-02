import { useEffect, useState } from "react";
import { subscribeStockDataChanges } from "@/data/stock-data-source";
export function useStockRefresh() {
  const [version, setVersion] = useState(0);
  useEffect(() => subscribeStockDataChanges(() => setVersion((v) => v + 1)), []);
  return version;
}
