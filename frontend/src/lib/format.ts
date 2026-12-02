const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const formatINR = (v: number | null) => (v == null ? "—" : inr.format(v));

export const formatPct = (v: number, digits = 2) =>
  `${v > 0 ? "+" : v < 0 ? "-" : ""}${Math.abs(v).toFixed(digits)}%`;

/** Indian volume notation: K / L (lakh) / Cr (crore). */
export function formatVolume(v: number) {
  if (v >= 1e7) return `${(v / 1e7).toFixed(2)} Cr`;
  if (v >= 1e5) return `${(v / 1e5).toFixed(2)} L`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(1)} K`;
  return String(v);
}

/** "2023-01-02" -> "02 Jan 2023" */
export function formatDate(iso: string | null) {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-");
  return `${d} ${months[Number(m) - 1]} ${y}`;
}

/** "2023-01-02" -> "Jan '23" */
export function formatMonthShort(iso: string) {
  const [y, m] = iso.split("-");
  return `${months[Number(m) - 1]} '${(y ?? "").slice(2)}`;
}

export const returnTone = (v: number | null) =>
  v == null
    ? "text-muted-foreground"
    : v > 0
      ? "text-positive"
      : v < 0
        ? "text-negative"
        : "text-muted-foreground";
