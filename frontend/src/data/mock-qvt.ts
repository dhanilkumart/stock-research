// MOCK/DEMO DATA — replace with the real Trendlyne QVT record for a stock.
import type { QvtAnalysis } from "@/types/stock";
import { hashString, mulberry32 } from "./mock-random";

const Q = [
  "Consistent return on equity and healthy operating cash flows over recent years.",
  "Moderate earnings consistency; margins have been volatile in recent quarters.",
  "Weak profitability trend with rising leverage relative to peers.",
];
const V = [
  "Trading below its historical valuation band relative to industry peers.",
  "Valued roughly in line with industry averages.",
  "Trading at a premium to industry peers and its own history.",
];
const T = [
  "Price is above key moving averages with positive momentum.",
  "Neutral momentum; price consolidating within a range.",
  "Price below key moving averages with weakening momentum.",
];

const pick = (arr: string[], score: number) =>
  (score >= 60 ? arr[0] : score >= 35 ? arr[1] : arr[2])!;

export function getMockQvt(stockId: string): QvtAnalysis {
  const rng = mulberry32(hashString(`${stockId}:qvt`));
  const quality_score = Math.round(15 + rng() * 80);
  const valuation_score = Math.round(10 + rng() * 80);
  const technical_score = Math.round(10 + rng() * 85);
  return {
    quality_score,
    quality_insight: pick(Q, quality_score),
    valuation_score,
    valuation_insight: pick(V, valuation_score),
    technical_score,
    technical_insight: pick(T, technical_score),
    analysis_date: "2026-10-03",
  };
}
