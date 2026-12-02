import type { ReturnOperator } from "@/types/stock";

export const RETURN_OPERATORS: { value: ReturnOperator; label: string; symbol: string }[] = [
  { value: "gt", label: "Greater than", symbol: ">" },
  { value: "gte", label: "Greater than or equal", symbol: "≥" },
  { value: "lt", label: "Less than", symbol: "<" },
  { value: "lte", label: "Less than or equal", symbol: "≤" },
  { value: "between", label: "Between", symbol: "↔" },
];

export function matchesReturn(r: number, op: ReturnOperator, v: number, v2: number | null) {
  switch (op) {
    case "gt":
      return r > v;
    case "gte":
      return r >= v;
    case "lt":
      return r < v;
    case "lte":
      return r <= v;
    case "between": {
      const hi = v2 ?? v;
      return r >= Math.min(v, hi) && r <= Math.max(v, hi);
    }
  }
}

export const calcReturn = (start: number, end: number) => ((end - start) / start) * 100;

/** ISO date `years` before `iso`. */
export function yearsBefore(iso: string, years: number) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCFullYear(d.getUTCFullYear() - years);
  return d.toISOString().slice(0, 10);
}
