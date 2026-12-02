import type { SWOTAnalysis as SWOTAnalysisData } from "@/types/stock";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

function Quad({
  title,
  count,
  text,
  accent,
}: {
  title: string;
  count: number | null;
  text: string | null;
  accent: string;
}) {
  const items = (text ?? "").split("\n").filter(Boolean);
  return (
    <div className="rounded-md border border-border bg-background p-3">
      <div className="flex items-center justify-between">
        <span className="flex items-center gap-2 text-sm font-medium">
          <span className={cn("size-2 rounded-sm", accent)} aria-hidden />
          {title}
        </span>
        <span className="font-mono text-sm tabular text-muted-foreground">{count ?? "—"}</span>
      </div>
      {items.length === 0 && (
        <p className="mt-2 text-sm text-muted-foreground">No details available.</p>
      )}
      <ul className="mt-2 space-y-1 text-sm text-muted-foreground">
        {items.map((t) => (
          <li key={t} className="flex gap-2">
            <span aria-hidden>·</span>
            {t}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function SWOTAnalysis({ data }: { data: SWOTAnalysisData }) {
  return (
    <section aria-labelledby="swot-h">
      <div className="mb-3 flex items-baseline justify-between">
        <h3 id="swot-h" className="text-sm font-semibold">
          SWOT Analysis
        </h3>
        <span className="text-xs text-muted-foreground">
          As of {formatDate(data.analysis_date)}
        </span>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Quad
          title="Strengths"
          count={data.strengths_count}
          text={data.strengths_text}
          accent="bg-positive"
        />
        <Quad
          title="Weaknesses"
          count={data.weakness_count}
          text={data.weakness_text}
          accent="bg-negative"
        />
        <Quad
          title="Opportunities"
          count={data.opportunities_count}
          text={data.opportunities_text}
          accent="bg-chart-2"
        />
        <Quad
          title="Threats"
          count={data.threats_count}
          text={data.threats_text}
          accent="bg-warning"
        />
      </div>
    </section>
  );
}
