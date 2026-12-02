import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { StockListItem } from "@/types/stock";
import type { CollectionConfig, LocalOperation } from "@/lib/collection";
import { MESSAGES } from "@/lib/collection";
import { collectionReferenceKey } from "@/hooks/use-historical-collection";
import { HistoricalCollection } from "@/components/stocks/HistoricalCollection";
import { StockDetailModal } from "@/components/stocks/StockDetailModal";

const mocks = vi.hoisted(() => ({
  config: vi.fn(),
  start: vi.fn(),
  read: vi.fn(),
  resume: vi.fn(),
  publish: vi.fn(),
  history: vi.fn(),
  qvt: vi.fn(),
  swot: vi.fn(),
  listeners: new Set<(id: string) => void>(),
}));
vi.mock("@/data/stock-data-source", () => ({
  fetchCollectionConfig: mocks.config,
  startCollection: mocks.start,
  readCollection: mocks.read,
  resumeCollection: mocks.resume,
  publishStockImport: mocks.publish,
  fetchPriceHistory: mocks.history,
  fetchQvt: mocks.qvt,
  fetchSwot: mocks.swot,
  subscribeStockDataChanges: (cb: (id: string) => void) => {
    mocks.listeners.add(cb);
    return () => mocks.listeners.delete(cb);
  },
}));
vi.mock("@/components/ui/select", () => ({
  Select: ({
    value,
    onValueChange,
    children,
  }: {
    value: string;
    onValueChange: (s: string) => void;
    children: ReactNode;
  }) => (
    <select
      aria-label="Import replacement policy"
      value={value}
      onChange={(e) => onValueChange(e.target.value)}
    >
      {children}
    </select>
  ),
  SelectTrigger: () => null,
  SelectValue: () => null,
  SelectContent: ({ children }: { children: ReactNode }) => <>{children}</>,
  SelectItem: ({ value, children }: { value: string; children: ReactNode }) => (
    <option value={value}>{children}</option>
  ),
}));
vi.mock("@/components/charts/StockPriceChart", () => ({
  StockPriceChart: ({ data }: { data: { close: number }[] }) => (
    <div data-testid="history">{data.map((bar) => bar.close).join(",")}</div>
  ),
}));
vi.mock("@/components/stocks/StockPerformanceSummary", () => ({
  StockPerformanceSummary: () => null,
}));
vi.mock("@/components/analysis/QVTAnalysis", () => ({ QVTAnalysis: () => null }));
vi.mock("@/components/analysis/SWOTAnalysis", () => ({ SWOTAnalysis: () => null }));

const stock: StockListItem = {
  id: "00000000-0000-4000-8000-000000000001",
  nse_symbol: "RELIANCE",
  canonical_name: "Reliance",
  bse_code: "",
  isin: "",
  dhan_security_id: "",
  industry: null,
  listing_status: "active",
  latest_price: null,
  latest_trade_date: null,
  return_1y: null,
};
const opId = "00000000-0000-4000-8000-000000000002";
const input = {
  stock_id: stock.id,
  from_date: "2023-11-30",
  to_date: "2026-11-30",
  replacement_policy: "reject" as const,
};
const config: CollectionConfig = {
  enabled: true,
  supported_symbols: ["RELIANCE"],
  today: "2026-12-01",
  max_range_days: 1097,
  defaults: { from: input.from_date, to: input.to_date },
};
const operation = (status: LocalOperation["status"]): LocalOperation => ({
  operation_id: opId,
  job_id: opId,
  stock_id: stock.id,
  status,
  remote_status: null,
  replacement_policy: "reject",
  updated_at: "2026-12-01T00:00:00Z",
  rows_processed: status === "completed" ? 2 : null,
  error: null,
});
function retain() {
  localStorage.setItem(
    collectionReferenceKey(stock.id),
    JSON.stringify({ version: 1, input, operationId: opId, pending: false }),
  );
}
async function show() {
  render(<HistoricalCollection stock={stock} />);
  fireEvent.click(screen.getByRole("button", { name: "Collect historical data" }));
  await waitFor(() =>
    expect(screen.getByLabelText("Collection start date")).toHaveValue(input.from_date),
  );
}
beforeEach(() => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  const saved = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => saved.get(key) ?? null,
    setItem: (key: string, value: string) => saved.set(key, value),
    removeItem: (key: string) => saved.delete(key),
    clear: () => saved.clear(),
    key: (index: number) => [...saved.keys()][index] ?? null,
    get length() {
      return saved.size;
    },
  });
  mocks.listeners.clear();
  mocks.config.mockResolvedValue(config);
  mocks.start.mockResolvedValue({ ok: true, operation: operation("queued") });
  mocks.read.mockResolvedValue({ ok: true, operation: operation("queued") });
  mocks.resume.mockResolvedValue({ ok: true, operation: operation("queued") });
  mocks.publish.mockImplementation((_op, id) => mocks.listeners.forEach((cb) => cb(id)));
  mocks.history.mockResolvedValue([
    { trade_date: "2026-11-30", open: 1, high: 2, low: 1, close: 2, volume: 5 },
  ]);
  mocks.qvt.mockResolvedValue(null);
  mocks.swot.mockResolvedValue(null);
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.clearAllMocks();
  vi.unstubAllGlobals();
});

describe("collection controls", () => {
  it("omits collection forms for unsupported stocks", () => {
    render(<HistoricalCollection stock={{ ...stock, nse_symbol: "TCS" }} />);
    expect(
      screen.queryByRole("button", { name: "Collect historical data" }),
    ).not.toBeInTheDocument();
    expect(mocks.config).not.toHaveBeenCalled();
  });
  it("is disabled by server configuration", async () => {
    mocks.config.mockResolvedValue({ ...config, enabled: false });
    await show();
    expect(screen.getByRole("button", { name: "Start collection" })).toBeDisabled();
    expect(screen.getByText(/Collection is disabled/)).toBeInTheDocument();
    expect(mocks.start).not.toHaveBeenCalled();
  });
  it("defaults to reject, saves intent first and prevents double submissions", async () => {
    let finish!: (value: unknown) => void;
    mocks.start.mockImplementation(
      () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    );
    await show();
    expect(screen.getByRole("combobox")).toHaveValue("reject");
    const button = screen.getByRole("button", { name: "Start collection" });
    fireEvent.click(button);
    fireEvent.click(button);
    expect(mocks.start).toHaveBeenCalledExactlyOnceWith(input);
    expect(JSON.parse(localStorage.getItem(collectionReferenceKey(stock.id))!).pending).toBe(true);
    await act(async () => finish({ ok: true, operation: operation("queued") }));
  });
  it.each(["replace-breeze", "replace-any"])(
    "requires explicit acknowledgement for %s",
    async (policy) => {
      await show();
      fireEvent.change(screen.getByRole("combobox"), { target: { value: policy } });
      expect(screen.getByRole("button", { name: "Start collection" })).toBeDisabled();
      expect(screen.getByText(/Previous price values are not retained/)).toBeInTheDocument();
      fireEvent.click(screen.getByRole("checkbox"));
      fireEvent.click(screen.getByRole("button", { name: "Start collection" }));
      expect(mocks.start).toHaveBeenCalledWith({ ...input, replacement_policy: policy });
    },
  );
  it.each([
    ["2026-11-30", "2023-11-30", /Start date must/],
    ["2023-11-30", "2026-12-01", /completed days before today/],
    ["2020-01-01", "2026-11-30", /at most 1097/],
  ])("validates dates %s to %s before submitting", async (from, to, message) => {
    await show();
    fireEvent.change(screen.getByLabelText("Collection start date"), { target: { value: from } });
    fireEvent.change(screen.getByLabelText("Collection end date"), { target: { value: to } });
    expect(screen.getByText(message)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start collection" })).toBeDisabled();
    expect(mocks.start).not.toHaveBeenCalled();
  });
  it.each(Object.keys(MESSAGES) as LocalOperation["status"][])(
    "shows the actual %s state",
    async (state) => {
      retain();
      mocks.read.mockResolvedValue({ ok: true, operation: operation(state) });
      render(<HistoricalCollection stock={stock} />);
      await screen.findByText(MESSAGES[state]);
      if (state === "completed")
        expect(screen.getByText(/2 input rows processed, including unchanged/)).toBeInTheDocument();
      if (state === "attention_required") {
        expect(
          screen.queryByRole("button", { name: "Resume existing operation" }),
        ).not.toBeInTheDocument();
        expect(screen.getByRole("button", { name: "Start collection" })).toBeDisabled();
      }
      if (state !== "completed") expect(mocks.publish).not.toHaveBeenCalled();
    },
  );
  it("polls active states, then stops and publishes completion", async () => {
    vi.useFakeTimers();
    retain();
    mocks.read
      .mockResolvedValueOnce({ ok: true, operation: operation("queued") })
      .mockResolvedValueOnce({ ok: true, operation: operation("running") })
      .mockResolvedValue({ ok: true, operation: operation("completed") });
    await act(async () => {
      render(<HistoricalCollection stock={stock} />);
    });
    expect(screen.getByText(MESSAGES.queued)).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.getByText(MESSAGES.running)).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(2000);
    });
    expect(screen.getByText(MESSAGES.completed)).toBeInTheDocument();
    await act(async () => {
      vi.advanceTimersByTime(10000);
    });
    expect(mocks.read).toHaveBeenCalledTimes(3);
    expect(mocks.publish).toHaveBeenCalledExactlyOnceWith(opId, stock.id);
  });
  it.each(["failed", "attention_required", "waiting_retry"] as const)(
    "does not poll or refresh %s",
    async (state) => {
      retain();
      mocks.read.mockResolvedValue({ ok: true, operation: operation(state) });
      render(<HistoricalCollection stock={stock} />);
      await screen.findByText(MESSAGES[state]);
      vi.useFakeTimers();
      await act(async () => {
        vi.advanceTimersByTime(12000);
      });
      expect(mocks.read).toHaveBeenCalledTimes(1);
      expect(mocks.publish).not.toHaveBeenCalled();
    },
  );
  it("resumes only the saved retryable operation", async () => {
    retain();
    mocks.read.mockResolvedValueOnce({ ok: true, operation: operation("waiting_retry") });
    render(<HistoricalCollection stock={stock} />);
    await screen.findByText(MESSAGES.waiting_retry);
    fireEvent.click(screen.getByRole("button", { name: "Resume existing operation" }));
    await waitFor(() => expect(mocks.resume).toHaveBeenCalledExactlyOnceWith(opId));
    expect(mocks.start).not.toHaveBeenCalled();
  });
  it("recovers the reference after a browser remount without a new submission", async () => {
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Start collection" }));
    await screen.findByText(MESSAGES.queued);
    cleanup();
    mocks.read.mockClear();
    render(<HistoricalCollection stock={stock} />);
    await waitFor(() => expect(mocks.read).toHaveBeenCalledWith(opId));
    expect(mocks.start).toHaveBeenCalledTimes(1);
  });
  it("retains an uncertain response and recovers identical intent explicitly", async () => {
    mocks.start.mockRejectedValueOnce(new Error("untrusted transport detail"));
    await show();
    fireEvent.click(screen.getByRole("button", { name: "Start collection" }));
    await screen.findByText(/request outcome is uncertain/);
    expect(mocks.start).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Recover saved request" }));
    await waitFor(() => expect(mocks.start).toHaveBeenCalledTimes(2));
    expect(mocks.start.mock.calls[1]![0]).toEqual(input);
    expect(screen.queryByText("untrusted transport detail")).not.toBeInTheDocument();
  });
});

describe("modal history refresh", () => {
  it("refreshes history after completion and ignores stale pre-import responses", async () => {
    let old!: (value: unknown) => void;
    mocks.history.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          old = resolve;
        }),
    );
    retain();
    mocks.read.mockResolvedValue({ ok: true, operation: operation("completed") });
    render(<StockDetailModal stock={stock} open onOpenChange={() => {}} />);
    await waitFor(() => expect(screen.getByTestId("history")).toHaveTextContent("2"));
    expect(mocks.history).toHaveBeenCalledTimes(2);
    await act(async () => old([{ close: 999 }]));
    expect(screen.getByTestId("history")).toHaveTextContent("2");
    expect(screen.getByTestId("history")).not.toHaveTextContent("999");
  });
  it("does not allow a previous stock request to overwrite the current stock", async () => {
    let old!: (value: unknown) => void;
    mocks.history.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          old = resolve;
        }),
    );
    const props = { open: true, onOpenChange: () => {} };
    const view = render(<StockDetailModal {...props} stock={stock} />);
    view.rerender(
      <StockDetailModal {...props} stock={{ ...stock, id: opId, nse_symbol: "TCS" }} />,
    );
    await screen.findByTestId("history");
    await act(async () => old([{ close: 999 }]));
    expect(screen.getByTestId("history")).not.toHaveTextContent("999");
  });
});

it("refuses a saved operation whose returned replacement policy changes", async () => {
  retain();
  mocks.read.mockResolvedValue({
    ok: true,
    operation: { ...operation("completed"), replacement_policy: "replace-any" },
  });
  await show();
  await waitFor(() =>
    expect(screen.getByText(/Operation identity does not match/)).toBeInTheDocument(),
  );
  expect(mocks.publish).not.toHaveBeenCalled();
  expect(mocks.resume).not.toHaveBeenCalled();
});

it("retains the saved operation when resume returns another operation ID", async () => {
  retain();
  mocks.read.mockResolvedValue({ ok: true, operation: operation("waiting_retry") });
  mocks.resume.mockResolvedValue({
    ok: true,
    operation: { ...operation("queued"), operation_id: "00000000-0000-4000-8000-000000000099" },
  });
  await show();
  await screen.findByText(MESSAGES.waiting_retry);
  fireEvent.click(screen.getByRole("button", { name: "Resume existing operation" }));
  await waitFor(() => expect(mocks.resume).toHaveBeenCalledExactlyOnceWith(opId));
  await waitFor(() =>
    expect(JSON.parse(localStorage.getItem(collectionReferenceKey(stock.id))!).operationId).toBe(
      opId,
    ),
  );
  expect(mocks.publish).not.toHaveBeenCalled();
});
