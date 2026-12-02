import { afterEach, expect, it, vi } from "vitest";
const mocks = vi.hoisted(() => ({ listStocks: vi.fn() }));
vi.mock("@/data/stock-functions", () => ({ listStocks: mocks.listStocks }));
import {
  fetchStockList,
  publishStockImport,
  subscribeStockDataChanges,
} from "@/data/stock-data-source";
afterEach(() => {
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});
it("notifies all reload subscribers once and invalidates pre-import list requests", async () => {
  vi.stubGlobal("localStorage", { setItem: vi.fn() });
  let old!: (rows: never[]) => void;
  mocks.listStocks
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          old = resolve;
        }),
    )
    .mockResolvedValue([]);
  const pending = fetchStockList();
  const first = vi.fn(),
    second = vi.fn();
  const stopFirst = subscribeStockDataChanges(first),
    stopSecond = subscribeStockDataChanges(second);
  publishStockImport("completed-operation", "stock-id");
  publishStockImport("completed-operation", "stock-id");
  expect(first).toHaveBeenCalledExactlyOnceWith("stock-id");
  expect(second).toHaveBeenCalledExactlyOnceWith("stock-id");
  await fetchStockList();
  expect(mocks.listStocks).toHaveBeenCalledTimes(2);
  old([]);
  await pending;
  stopFirst();
  stopSecond();
});
