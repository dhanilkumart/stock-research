import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { ReactNode } from "react";
import type { DailyPrice } from "@/types/stock";
import { StockPriceChart } from "@/components/charts/StockPriceChart";
vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: ReactNode }) => <>{children}</>,
  ComposedChart: ({ data }: { data: DailyPrice[] }) => (
    <div data-testid="chart-window">
      {data[0]?.trade_date}|{data.at(-1)?.trade_date}|{data.length}
    </div>
  ),
  Area: () => null,
  Bar: () => null,
  CartesianGrid: () => null,
  Tooltip: () => null,
  XAxis: () => null,
  YAxis: () => null,
}));
// Sparse synthetic chart fixtures only; never submitted to the application importer.
const history: DailyPrice[] = Array.from({ length: 31 }, (_, index) => {
  const date = new Date("2023-11-30T00:00:00Z");
  date.setUTCDate(date.getUTCDate() + index * 36);
  return {
    trade_date: index === 30 ? "2026-11-30" : date.toISOString().slice(0, 10),
    open: 10,
    high: 12,
    low: 9,
    close: 11,
    volume: 100,
  };
});
afterEach(cleanup);
it("keeps period, zoom and reset controls working after three-year history arrives", () => {
  const view = render(<StockPriceChart data={history.slice(-5)} />);
  fireEvent.click(screen.getByRole("radio", { name: "3Y" }));
  view.rerender(<StockPriceChart data={history} />);
  expect(screen.getByTestId("chart-window")).toHaveTextContent("2023-11-30|2026-11-30|31");
  fireEvent.click(screen.getByRole("radio", { name: "5Y" }));
  expect(screen.getByTestId("chart-window")).toHaveTextContent("|31");
  fireEvent.click(screen.getByRole("radio", { name: "All" }));
  fireEvent.keyDown(screen.getByRole("img"), { key: "+" });
  expect(screen.getByRole("button", { name: "Reset Zoom" })).toBeEnabled();
  fireEvent.click(screen.getByRole("button", { name: "Reset Zoom" }));
  expect(screen.getByTestId("chart-window")).toHaveTextContent("|31");
});
it("updates untouched custom bounds after import while preserving edited bounds", () => {
  const old = history.slice(0, 8);
  const view = render(<StockPriceChart data={old} />);
  view.rerender(<StockPriceChart data={history} />);
  fireEvent.click(screen.getByRole("radio", { name: "Custom" }));
  expect(screen.getByLabelText("To")).toHaveValue("2026-11-30");
  fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-01-01" } });
  view.rerender(
    <StockPriceChart data={[...history, { ...history[30]!, trade_date: "2026-12-01" }]} />,
  );
  expect(screen.getByLabelText("To")).toHaveValue("2026-01-01");
});
