import { useEffect, useId, useState } from "react";
import type { StockListItem } from "@/types/stock";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useHistoricalCollection } from "@/hooks/use-historical-collection";
import { ACTIVE, MESSAGES, POLICY_TEXT, validateCollection, type Policy } from "@/lib/collection";

export function HistoricalCollection({ stock }: { stock: StockListItem }) {
  if (stock.nse_symbol !== "RELIANCE")
    return (
      <p className="text-xs text-muted-foreground">
        Historical collection currently supports NSE RELIANCE only.
      </p>
    );
  return <CollectionForm key={stock.id} stock={stock} />;
}
function CollectionForm({ stock }: { stock: StockListItem }) {
  const collection = useHistoricalCollection(stock.id, stock.nse_symbol);
  const { config, reference, operation, busy, enabled, error, storageReady } = collection;
  const [expanded, setExpanded] = useState(false);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [policy, setPolicy] = useState<Policy>("reject");
  const [acknowledged, setAcknowledged] = useState(false);
  const id = useId();
  useEffect(() => {
    if (reference) {
      setFrom(reference.input.from_date);
      setTo(reference.input.to_date);
      setPolicy(reference.input.replacement_policy);
      setAcknowledged(false);
      setExpanded(true);
    } else if (config?.defaults) {
      setFrom(config.defaults.from);
      setTo(config.defaults.to);
    }
  }, [config, reference]);
  const locked =
    busy ||
    reference?.pending ||
    (!!reference?.operationId && !operation) ||
    (!!operation &&
      (ACTIVE.has(operation.status) ||
        ["waiting_retry", "attention_required"].includes(operation.status)));
  const input = { stock_id: stock.id, from_date: from, to_date: to, replacement_policy: policy };
  const validation = config ? validateCollection(input, config) : "Loading collection settings.";
  const alreadyCompleted =
    operation?.status === "completed" &&
    reference?.input.from_date === from &&
    reference?.input.to_date === to &&
    reference?.input.replacement_policy === policy;
  return (
    <section
      className="space-y-3 rounded-lg border border-border p-3"
      aria-label="Historical data collection"
    >
      <Button
        type="button"
        variant="outline"
        size="sm"
        aria-expanded={expanded}
        onClick={() => setExpanded((v) => !v)}
      >
        Collect historical data
      </Button>
      {config && !enabled && (
        <p className="text-xs text-muted-foreground">
          Collection is disabled or unavailable in server configuration.
        </p>
      )}
      {expanded && (
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            if (
              !locked &&
              !validation &&
              !alreadyCompleted &&
              (policy === "reject" || acknowledged)
            )
              void collection.start(input);
          }}
        >
          <p className="text-xs text-muted-foreground">
            NSE RELIANCE · Daily OHLCV · Three years of completed sessions. Returned coverage may be
            shorter; no missing prices are filled.
          </p>
          {!config?.defaults && config && (
            <p className="text-xs text-muted-foreground">
              Calendar coverage needs review. Select completed-session dates manually.
            </p>
          )}
          <fieldset disabled={!enabled || !!locked || !storageReady} className="space-y-3">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <Label htmlFor={`${id}-from`}>Collection start date</Label>
                <Input
                  id={`${id}-from`}
                  type="date"
                  value={from}
                  max={to || config?.today}
                  onChange={(e) => setFrom(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor={`${id}-to`}>Collection end date</Label>
                <Input
                  id={`${id}-to`}
                  type="date"
                  value={to}
                  max={config?.today}
                  onChange={(e) => setTo(e.target.value)}
                  required
                />
              </div>
            </div>
            <div className="space-y-1">
              <Label htmlFor={`${id}-policy`}>Import replacement policy</Label>
              <Select
                value={policy}
                onValueChange={(value) => {
                  setPolicy(value as Policy);
                  setAcknowledged(false);
                }}
              >
                <SelectTrigger id={`${id}-policy`}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="reject">Reject conflicting existing data</SelectItem>
                  <SelectItem value="replace-breeze">Replace existing Breeze data</SelectItem>
                  <SelectItem value="replace-any">Replace data from any provider</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <p className="text-xs text-muted-foreground">{POLICY_TEXT[policy]}</p>
            {policy !== "reject" && (
              <div className="flex items-start gap-2">
                <Checkbox
                  id={`${id}-ack`}
                  checked={acknowledged}
                  onCheckedChange={(value) => setAcknowledged(value === true)}
                />
                <Label htmlFor={`${id}-ack`} className="text-xs">
                  I understand existing prices may be replaced and previous values will not be
                  retained.
                </Label>
              </div>
            )}
          </fieldset>
          {validation && <p className="text-xs text-muted-foreground">{validation}</p>}
          {alreadyCompleted && (
            <p className="text-xs text-muted-foreground">
              This range and policy have already been processed.
            </p>
          )}
          <Button
            type="submit"
            size="sm"
            disabled={
              !enabled ||
              !!locked ||
              !storageReady ||
              !!validation ||
              !!alreadyCompleted ||
              (policy !== "reject" && !acknowledged)
            }
          >
            {busy ? "Saving request…" : "Start collection"}
          </Button>
        </form>
      )}
      {reference?.pending && !reference.operationId && (
        <div role="status" className="space-y-2 text-xs">
          <p>The request reference is saved. Recover it before starting anything else.</p>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={!enabled || busy}
            onClick={() => void collection.recover()}
          >
            Recover saved request
          </Button>
        </div>
      )}
      {operation && (
        <div role="status" aria-live="polite" className="space-y-2 text-xs">
          <p>{MESSAGES[operation.status]}</p>
          {operation.status === "completed" && (
            <p>
              {operation.rows_processed === null
                ? "Input row count unavailable."
                : `${operation.rows_processed.toLocaleString("en-IN")} input rows processed, including unchanged existing Breeze rows.`}
            </p>
          )}
          {operation.error && <p>{operation.error.message}</p>}
          {operation.status === "attention_required" && (
            <p className="font-medium text-destructive">
              This interface will not repeat an uncertain import. Resume is disabled.
            </p>
          )}
          {["prepared", "waiting_retry"].includes(operation.status) && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!enabled || busy}
              onClick={() => void collection.resume()}
            >
              Resume existing operation
            </Button>
          )}
        </div>
      )}
      {error && (
        <div role="alert" className="space-y-2 text-xs text-destructive">
          <p>{error}</p>
          {reference?.operationId && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={!enabled || busy}
              onClick={collection.checkStatus}
            >
              Check saved operation
            </Button>
          )}
        </div>
      )}
    </section>
  );
}
