import type { QVTAnalysis as QVTAnalysisData } from "@/types/stock";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const tone = (s: number) => (s >= 60 ? "bg-positive" : s >= 35 ? "bg-warning" : "bg-negative");
const label = (s: number) => (s >= 60 ? "High" : s >= 35 ? "Medium" : "Low");

function ScoreCard({
  title,
  score,
  insight,
}: {
  title: string;
  score: number | null;
  insight: string | null;
}) {
  return (
    <div className="rounded-md border border-border bg-background p-3">
      <div className="flex items-baseline justify-between">
        <span className="text-xs uppercase tracking-wider text-muted-foreground">{title}</span>
        <span className="text-[11px] text-muted-foreground">
          {score == null ? "Unavailable" : label(score)}
        </span>
      </div>
      <div className="mt-1 font-mono text-2xl font-semibold tabular">
        {score ?? "—"}
        <span className="text-sm text-muted-foreground">/100</span>
      </div>
      <div
        className="mt-2 h-1.5 rounded-full bg-muted"
        role="progressbar"
        aria-valuenow={score ?? undefined}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={`${title} score`}
      >
        <div
          className={cn("h-full rounded-full", score == null ? "bg-muted" : tone(score))}
          style={{ width: `${score ?? 0}%` }}
        />
      </div>
      <p className="mt-3 text-sm leading-snug text-muted-foreground">
        {insight ?? "No insight available."}
      </p>
    </div>
  );
}

export function QVTAnalysis({ data }: { data: QVTAnalysisData }) {
  return (
    <section aria-labelledby="qvt-h">
      <div className="mb-3 flex items-baseline justify-between">
        <h3 id="qvt-h" className="text-sm font-semibold">
          QVT Analysis
        </h3>
        <span className="text-xs text-muted-foreground">
          As of {formatDate(data.analysis_date)}
        </span>
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        <ScoreCard title="Quality" score={data.quality_score} insight={data.quality_insight} />
        <ScoreCard
          title="Valuation"
          score={data.valuation_score}
          insight={data.valuation_insight}
        />
        <ScoreCard
          title="Technical"
          score={data.technical_score}
          insight={data.technical_insight}
        />
      </div>
    </section>
  );
}
