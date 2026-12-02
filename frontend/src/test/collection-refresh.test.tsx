import {
  act,
  cleanup,
  fireEvent,
  render,
  renderHook,
  screen,
  waitFor,
} from "@testing-library/react";
import type { ComponentType } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { useStockList } from "@/hooks/use-stock-list";
import { collectionDefaults } from "@/lib/collection-dates";
import type { PerformanceFilter, StockListItem } from "@/types/stock";
import { Route } from "@/routes/performance";
const mocks = vi.hoisted(() => ({
  list: vi.fn(),
  bounds: vi.fn(),
  performance: vi.fn(),
  listeners: new Set<(id: string) => void>(),
}));
vi.mock("@/data/stock-data-source", () => ({
  fetchStockList: mocks.list,
  fetchDateBounds: mocks.bounds,
  fetchPerformanceScreen: mocks.performance,
  subscribeStockDataChanges: (cb: (id: string) => void) => {
    mocks.listeners.add(cb);
    return () => mocks.listeners.delete(cb);
  },
}));
vi.mock("@/components/performance/PerformanceFilters", () => ({
  PerformanceFilters: ({
    initial,
    onApply,
  }: {
    initial: PerformanceFilter;
    onApply: (q: PerformanceFilter) => void;
  }) => (
    <button onClick={() => onApply({ ...initial, from: "2024-01-02", value: 7 })}>
      Apply selected query
    </button>
  ),
}));
vi.mock("@/components/performance/PerformanceResults", () => ({
  PerformanceResults: () => <div>Results</div>,
}));
vi.mock("@/components/performance/PerformanceSummary", () => ({ PerformanceSummary: () => null }));
const row = {
  id: "00000000-0000-4000-8000-000000000001",
  nse_symbol: "RELIANCE",
  canonical_name: "Reliance",
  listing_status: "active",
  industry: null,
} as StockListItem;
beforeEach(() => {
  mocks.listeners.clear();
  mocks.list.mockResolvedValue([row]);
  mocks.bounds.mockResolvedValue({ first: "2023-11-30", latest: "2026-11-30" });
  mocks.performance.mockResolvedValue([]);
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});
it("defaults to completed NSE sessions and excludes holidays and today in IST", () => {
  expect(collectionDefaults(new Date("2026-12-01T00:00:00Z"))).toEqual({
    from: "2023-11-30",
    to: "2026-11-30",
  });
  expect(collectionDefaults(new Date("2026-01-27T00:00:00Z"))?.to).toBe("2026-01-23");
  expect(collectionDefaults(new Date("2026-02-02T00:00:00Z"))?.to).toBe("2026-02-01");
  expect(collectionDefaults(new Date("2026-11-09T00:00:00Z"))?.to).toBe("2026-11-08");
  expect(collectionDefaults(new Date("2028-12-01T00:00:00Z"))).toBeNull();
});
it("reloads stock quotes without clearing filters or accepting older results", async () => {
  let old!: (rows: StockListItem[]) => void;
  mocks.list.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        old = resolve;
      }),
  );
  const { result } = renderHook(() => useStockList());
  act(() => result.current.setFilters({ ...result.current.filters, query: "Reliance" }));
  act(() => mocks.listeners.forEach((cb) => cb(row.id)));
  await waitFor(() => expect(result.current.all).toEqual([row]));
  await act(async () => old([{ ...row, canonical_name: "Stale" }]));
  expect(result.current.filters.query).toBe("Reliance");
  expect(result.current.all?.[0]?.canonical_name).toBe("Reliance");
});
it("reloads date bounds and recalculates the user's selected performance query", async () => {
  const Page = Route.options.component as ComponentType;
  render(<Page />);
  await screen.findByRole("button", { name: "Apply selected query" });
  fireEvent.click(screen.getByRole("button", { name: "Apply selected query" }));
  await waitFor(() =>
    expect(mocks.performance).toHaveBeenLastCalledWith(
      expect.objectContaining({ from: "2024-01-02", value: 7 }),
    ),
  );
  const before = mocks.performance.mock.calls.length;
  act(() => mocks.listeners.forEach((cb) => cb(row.id)));
  await waitFor(() => expect(mocks.performance.mock.calls.length).toBeGreaterThan(before));
  expect(mocks.bounds).toHaveBeenCalledTimes(2);
  expect(mocks.list).toHaveBeenCalledTimes(2);
  expect(mocks.performance).toHaveBeenLastCalledWith(
    expect.objectContaining({ from: "2024-01-02", value: 7 }),
  );
});
