import type { DailyPrice } from "@/types/stock";

const M = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export type AxisResolution = "year" | "quarter" | "month" | "week" | "day";

/** Pick axis resolution from number of visible trading days (~21 per month). */
export function resolutionFor(visibleDays: number): AxisResolution {
  if (visibleDays > 600) return "year";
  if (visibleDays > 260) return "quarter";
  if (visibleDays > 70) return "month";
  if (visibleDays > 20) return "week";
  return "day";
}

/** Choose at most `max` tick dates at boundaries of the current resolution. */
export function buildTicks(data: DailyPrice[], res: AxisResolution, max = 8): string[] {
  const out: string[] = [];
  let prevKey = "";
  data.forEach((d, i) => {
    const [y, m, day] = d.trade_date.split("-");
    const mi = Number(m) - 1;
    let key: string;
    switch (res) {
      case "year":
        key = y!;
        break;
      case "quarter":
        key = `${y}-${Math.floor(mi / 3)}`;
        break;
      case "month":
        key = `${y}-${m}`;
        break;
      case "week":
        key = String(Math.floor((Date.parse(`${d.trade_date}T00:00:00Z`) / 864e5 + 3) / 7));
        break;
      default:
        key = `${y}-${m}-${day}`;
    }
    if (key !== prevKey && i > 0) out.push(d.trade_date);
    prevKey = key;
  });
  if (out.length <= max) return out;
  const step = Math.ceil(out.length / max);
  return out.filter((_, i) => i % step === 0);
}

export function tickLabel(iso: string, res: AxisResolution) {
  const [y, m, d] = iso.split("-");
  const mon = M[Number(m) - 1];
  switch (res) {
    case "year":
      return y!;
    case "quarter":
    case "month":
      return m === "01" ? `${mon} '${y!.slice(2)}` : mon!;
    default:
      return `${mon} ${Number(d)}`;
  }
}
