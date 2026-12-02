import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Area,
  Bar,
  CartesianGrid,
  ComposedChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { DailyPrice } from "@/types/stock";
import { yearsBefore } from "@/lib/performance";
import { buildTicks, resolutionFor, tickLabel } from "@/lib/chart-axis";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ChartTooltip } from "./ChartTooltip";
import { ChartToolbar, type ChartType } from "./ChartToolbar";
import type { ChartPeriod } from "./ChartRangeSelector";
import { VolumeChart } from "./VolumeChart";
import { ChartEmpty } from "@/components/states/States";

const MIN_DAYS = 10;
const Y_AXIS_W = 72;
const MARGIN_R = 8;

interface Window {
  start: number;
  end: number;
} // inclusive indices into data

export interface StockPriceChartProps {
  /** Daily EOD rows sorted ascending by trade_date. */
  data: DailyPrice[];
  defaultPeriod?: ChartPeriod;
  defaultType?: ChartType;
  onHover?: (bar: DailyPrice | null) => void;
  height?: number;
}

function lowerBound(data: DailyPrice[], date: string) {
  let lo = 0,
    hi = data.length;
  while (lo < hi) {
    const m = (lo + hi) >> 1;
    if (data[m]!.trade_date < date) lo = m + 1;
    else hi = m;
  }
  return Math.min(lo, data.length - 1);
}

/* Candle shape for a [low, high] range bar. */
function Candle(props: {
  x?: number;
  y?: number;
  width?: number;
  height?: number;
  payload?: DailyPrice;
}) {
  const { x = 0, y = 0, width = 0, height = 0, payload } = props;
  if (!payload) return null;
  const { open, close, high, low } = payload;
  const span = high - low || 1;
  const py = (v: number) => y + ((high - v) / span) * height;
  const up = close >= open;
  const color = up ? "var(--positive)" : "var(--negative)";
  const cx = x + width / 2;
  const bw = Math.max(1, width * 0.7);
  const top = py(Math.max(open, close));
  const bh = Math.max(1, Math.abs(py(open) - py(close)));
  return (
    <g>
      <line x1={cx} x2={cx} y1={y} y2={y + height} stroke={color} strokeWidth={1} />
      <rect
        x={cx - bw / 2}
        y={top}
        width={bw}
        height={bh}
        fill={up ? "var(--background)" : color}
        stroke={color}
        strokeWidth={1}
      />
    </g>
  );
}

/**
 * Interactive daily price chart.
 * - Wheel over chart: zoom in/out around cursor (finest resolution = 1 trading day).
 * - Drag: pan horizontally when zoomed.
 * - Presets 1Y/3Y/5Y/All/Custom set the visible window; Reset Zoom returns to the preset.
 */
export function StockPriceChart({
  data,
  defaultPeriod = "1Y",
  defaultType = "line",
  onHover,
  height = 288,
}: StockPriceChartProps) {
  const n = data.length;
  const last = data[n - 1]?.trade_date ?? "";
  const [period, setPeriod] = useState<ChartPeriod>(defaultPeriod);
  const [type, setType] = useState<ChartType>(defaultType);
  const [showVolume, setShowVolume] = useState(false);
  const [from, setFrom] = useState(() => (last ? yearsBefore(last, 2) : ""));
  const [to, setTo] = useState(last);
  const customEdited = useRef(false);
  useEffect(() => {
    if (last && !customEdited.current) {
      setFrom(yearsBefore(last, 2));
      setTo(last);
    }
  }, [last]);

  const presetWindow = useCallback(
    (p: ChartPeriod): Window => {
      if (!n) return { start: 0, end: 0 };
      if (p === "All") return { start: 0, end: n - 1 };
      if (p === "Custom") {
        const s = lowerBound(data, from);
        const e = Math.max(
          s,
          lowerBound(data, to) - (data[lowerBound(data, to)]!.trade_date > to ? 1 : 0),
        );
        return { start: s, end: e };
      }
      return { start: lowerBound(data, yearsBefore(last, Number(p[0]))), end: n - 1 };
    },
    [data, n, last, from, to],
  );

  const [win, setWin] = useState<Window>(() => presetWindow(defaultPeriod));
  const base = presetWindow(period);
  useEffect(() => {
    setWin(presetWindow(period));
  }, [period, from, to, data]); // eslint-disable-line react-hooks/exhaustive-deps
  const zoomed = win.start !== base.start || win.end !== base.end;

  const winRef = useRef(win);
  winRef.current = win;
  const boxRef = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; start: number; end: number } | null>(null);
  const [dragging, setDragging] = useState(false);

  const plotFrac = (clientX: number) => {
    const r = boxRef.current!.getBoundingClientRect();
    const w = r.width - Y_AXIS_W - MARGIN_R;
    return { frac: Math.min(1, Math.max(0, (clientX - r.left) / w)), w };
  };

  // Native non-passive wheel listener so the page/modal doesn't scroll while zooming.
  useEffect(() => {
    const el = boxRef.current;
    if (!el || n < 2) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const { start, end } = winRef.current;
      const len = end - start + 1;
      const dy = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? 100 : 1);
      const nextLen = Math.round(Math.min(n, Math.max(MIN_DAYS, len * Math.exp(dy * 0.0015))));
      if (nextLen === len) return;
      const { frac } = plotFrac(e.clientX);
      const anchor = start + frac * (len - 1);
      let s = Math.round(anchor - frac * (nextLen - 1));
      s = Math.max(0, Math.min(n - nextLen, s));
      setWin({ start: s, end: s + nextLen - 1 });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [n]);

  const onPointerDown = (e: React.PointerEvent) => {
    if (e.button !== 0) return;
    drag.current = { x: e.clientX, ...winRef.current };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d) return;
    const dx = e.clientX - d.x;
    if (!dragging && Math.abs(dx) > 3) setDragging(true);
    const len = d.end - d.start + 1;
    if (len >= n) return;
    const { w } = plotFrac(e.clientX);
    const shift = Math.round((-dx / w) * len);
    const s = Math.max(0, Math.min(n - len, d.start + shift));
    if (s !== winRef.current.start) setWin({ start: s, end: s + len - 1 });
  };
  const endDrag = () => {
    drag.current = null;
    setDragging(false);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    const { start, end } = win;
    const len = end - start + 1;
    const step = Math.max(1, Math.round(len * 0.1));
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault();
      const s = Math.max(0, Math.min(n - len, start + (e.key === "ArrowLeft" ? -step : step)));
      setWin({ start: s, end: s + len - 1 });
    } else if (e.key === "+" || e.key === "=" || e.key === "-") {
      e.preventDefault();
      const nl = Math.min(n, Math.max(MIN_DAYS, Math.round(len * (e.key === "-" ? 1.4 : 0.7))));
      const c = (start + end) / 2;
      const s = Math.max(0, Math.min(n - nl, Math.round(c - (nl - 1) / 2)));
      setWin({ start: s, end: s + nl - 1 });
    }
  };

  const slice = useMemo(() => data.slice(win.start, win.end + 1), [data, win]);
  const res = resolutionFor(slice.length);
  const ticks = useMemo(() => buildTicks(slice, res), [slice, res]);
  const fmt = useCallback((v: string) => tickLabel(v, res), [res]);

  if (n < 2) return <ChartEmpty />;

  const up = slice.length > 1 && slice[slice.length - 1]!.close >= slice[0]!.close;
  const stroke = up ? "var(--positive)" : "var(--negative)";
  const handleMove = (s: { activeTooltipIndex?: number }) => {
    if (typeof s?.activeTooltipIndex === "number") onHover?.(slice[s.activeTooltipIndex] ?? null);
  };
  const resLabel = `${slice.length} trading days · ${res === "day" ? "daily" : `by ${res}`}`;

  return (
    <div className="flex flex-col gap-3">
      <ChartToolbar
        period={zoomed ? null : period}
        onPeriod={(p) => {
          setPeriod(p);
          setWin(presetWindow(p));
        }}
        type={type}
        onType={setType}
        showVolume={showVolume}
        onVolume={setShowVolume}
        zoomed={zoomed}
        onReset={() => setWin(base)}
        resolutionLabel={resLabel}
      />
      {period === "Custom" && (
        <div className="flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <Label htmlFor="c-from" className="text-xs text-muted-foreground">
              From
            </Label>
            <Input
              id="c-from"
              type="date"
              value={from}
              max={to}
              onChange={(e) => {
                customEdited.current = true;
                setFrom(e.target.value);
              }}
              className="h-8 w-40 font-mono text-xs"
            />
          </div>
          <div className="flex flex-col gap-1">
            <Label htmlFor="c-to" className="text-xs text-muted-foreground">
              To
            </Label>
            <Input
              id="c-to"
              type="date"
              value={to}
              min={from}
              max={last}
              onChange={(e) => {
                customEdited.current = true;
                setTo(e.target.value);
              }}
              className="h-8 w-40 font-mono text-xs"
            />
          </div>
        </div>
      )}
      <div
        ref={boxRef}
        role="img"
        tabIndex={0}
        aria-label="Price history chart. Scroll to zoom, drag or use arrow keys to pan, plus and minus keys to zoom."
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={endDrag}
        onPointerCancel={endDrag}
        onMouseLeave={() => onHover?.(null)}
        onKeyDown={onKeyDown}
        className={`w-full touch-pan-y select-none rounded-sm ${dragging ? "cursor-grabbing" : zoomed ? "cursor-grab" : "cursor-crosshair"}`}
        style={{ height }}
      >
        {slice.length < 2 ? (
          <ChartEmpty message="No trading days in this range." />
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={slice}
              margin={{ top: 8, right: MARGIN_R, left: 0, bottom: 0 }}
              onMouseMove={handleMove}
              syncId="price"
            >
              <defs>
                <linearGradient id="px-fill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={stroke} stopOpacity={0.18} />
                  <stop offset="100%" stopColor={stroke} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="var(--border)" strokeDasharray="2 4" vertical={false} />
              <XAxis
                dataKey="trade_date"
                ticks={ticks}
                interval={0}
                tickFormatter={fmt}
                tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                hide={showVolume}
              />
              <YAxis
                orientation="right"
                domain={["auto", "auto"]}
                width={Y_AXIS_W}
                tickFormatter={(v) =>
                  `₹${Number(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
                }
                tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              {!dragging && (
                <Tooltip
                  cursor={{ stroke: "var(--muted-foreground)", strokeDasharray: "3 3" }}
                  content={<ChartTooltip />}
                  isAnimationActive={false}
                />
              )}
              {type === "line" ? (
                <Area
                  type="linear"
                  dataKey="close"
                  stroke={stroke}
                  strokeWidth={1.5}
                  fill="url(#px-fill)"
                  isAnimationActive={false}
                  dot={false}
                  activeDot={{ r: 3 }}
                />
              ) : (
                <Bar
                  dataKey={(d: DailyPrice) => [d.low, d.high]}
                  shape={<Candle />}
                  isAnimationActive={false}
                />
              )}
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </div>
      {showVolume && slice.length > 1 && (
        <VolumeChart data={slice} ticks={ticks} tickFormatter={fmt} />
      )}
      <p className="text-[11px] text-muted-foreground">
        Scroll to zoom · drag to pan · daily resolution is the finest available.
      </p>
    </div>
  );
}
