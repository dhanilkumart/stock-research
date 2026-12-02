import { SearchX, TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";

export function EmptyState({
  title = "No stocks match these filters",
  description = "Try widening the price range or clearing filters.",
  onReset,
}: {
  title?: string;
  description?: string;
  onReset?: (() => void) | undefined;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-4 py-16 text-center">
      <SearchX className="size-8 text-muted-foreground" aria-hidden />
      <p className="font-medium">{title}</p>
      <p className="max-w-sm text-sm text-muted-foreground">{description}</p>
      {onReset && (
        <Button variant="outline" size="sm" className="mt-2" onClick={onReset}>
          Clear filters
        </Button>
      )}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center gap-2 px-4 py-12 text-center"
    >
      <TriangleAlert className="size-7 text-negative" aria-hidden />
      <p className="text-sm text-muted-foreground">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}
