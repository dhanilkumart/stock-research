// MOCK/DEMO DATA — replace with the real SWOT record for a stock.
import type { SwotAnalysis } from "@/types/stock";
import { hashString, mulberry32 } from "./mock-random";

const S = [
  "Strong annual EPS growth",
  "Company with low debt",
  "Increasing promoter holding",
  "Rising net cash flow",
  "High piotroski score",
  "Growth in net profit with increasing margins",
];
const W = [
  "Declining revenue over last 2 quarters",
  "Low interest coverage ratio",
  "Promoter pledging increased",
  "Inefficient use of capital",
  "Decline in operating margins",
];
const O = [
  "Trading near 52-week high with high volume",
  "Brokers upgraded recommendation",
  "Positive breakout in price",
  "RSI indicating price strength",
  "Highest recent quarterly revenue",
];
const Th = [
  "Stock trading below 200 DMA",
  "Increasing trend in non-core income",
  "Mutual funds decreased holding",
  "High volatility relative to index",
  "Declining net cash flow",
];

function take(rng: () => number, arr: string[]) {
  const n = 1 + Math.floor(rng() * Math.min(arr.length, 5));
  const shuffled = [...arr].sort(() => rng() - 0.5).slice(0, n);
  return { count: n * (1 + Math.floor(rng() * 3)), text: shuffled.join("\n") };
}

export function getMockSwot(stockId: string): SwotAnalysis {
  const rng = mulberry32(hashString(`${stockId}:swot`));
  const s = take(rng, S);
  const w = take(rng, W);
  const o = take(rng, O);
  const t = take(rng, Th);
  return {
    strengths_count: s.count,
    strengths_text: s.text,
    weakness_count: w.count,
    weakness_text: w.text,
    opportunities_count: o.count,
    opportunities_text: o.text,
    threats_count: t.count,
    threats_text: t.text,
    analysis_date: "2026-10-03",
  };
}
