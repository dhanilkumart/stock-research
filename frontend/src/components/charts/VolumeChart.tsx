import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { DailyPrice } from "@/types/stock";
import { formatVolume } from "@/lib/format";

/** Volume bars; pass the same visible slice and syncId as the price chart to share the crosshair. */
export function VolumeChart({
  data,
  ticks,
  tickFormatter,
  syncId = "price",
}: {
  data: DailyPrice[];
  ticks: string[];
  tickFormatter: (v: string) => string;
  syncId?: string;
}) {
  return (
    <div className="h-20 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 0, right: 8, left: 0, bottom: 0 }} syncId={syncId}>
          <XAxis
            dataKey="trade_date"
            ticks={ticks}
            tickFormatter={tickFormatter}
            interval={0}
            tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            orientation="right"
            width={72}
            tickFormatter={(v) => formatVolume(Number(v))}
            tick={{ fill: "var(--muted-foreground)", fontSize: 10 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip cursor={{ fill: "var(--accent)" }} content={() => null} />
          <Bar dataKey="volume" isAnimationActive={false}>
            {data.map((d) => (
              <Cell
                key={d.trade_date}
                fill={d.close >= d.open ? "var(--positive)" : "var(--negative)"}
                fillOpacity={0.45}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
