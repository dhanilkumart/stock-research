import type { LocalOperation } from "@/data/breeze-local.server";
export type { LocalOperation };
export type Policy = LocalOperation["replacement_policy"];
export interface CollectionInput {
  stock_id: string;
  from_date: string;
  to_date: string;
  replacement_policy: Policy;
}
export interface CollectionConfig {
  enabled: boolean;
  supported_symbols: string[];
  max_range_days: number;
  today: string;
  defaults: { from: string; to: string } | null;
}
export const ACTIVE = new Set<LocalOperation["status"]>([
  "prepared",
  "submitting",
  "queued",
  "running",
  "downloading",
  "verified",
  "importing",
]);
export const MESSAGES: Record<LocalOperation["status"], string> = {
  prepared: "Request saved locally. Preparing the collection worker.",
  submitting: "Submitting the saved request to the bridge.",
  queued: "Collection is queued on the bridge.",
  running: "Collecting historical prices.",
  downloading: "Downloading and verifying historical prices.",
  verified: "Download verified. Preparing the local import.",
  importing: "Importing into the local database.",
  completed: "Historical data import completed.",
  waiting_retry: "Operation paused. Resume the existing request when ready.",
  failed: "Collection failed. No automatic retry will be made.",
  attention_required:
    "Manual review required. The database import outcome may be uncertain. Check local records before further collection.",
};
export const POLICY_TEXT: Record<Policy, string> = {
  reject:
    "New dates are inserted. Conflicting existing data rejects the entire import; identical Breeze rows are unchanged.",
  "replace-breeze":
    "Existing Breeze prices may be replaced. Other providers remain protected. Previous price values are not retained.",
  "replace-any":
    "Existing prices from any provider may be replaced and attributed to Breeze. Previous price values are not retained.",
};
export function validDate(value: string) {
  return (
    /^\d{4}-\d{2}-\d{2}$/.test(value) &&
    !Number.isNaN(Date.parse(`${value}T00:00:00Z`)) &&
    new Date(`${value}T00:00:00Z`).toISOString().slice(0, 10) === value
  );
}
export function validateCollection(
  input: CollectionInput,
  config: CollectionConfig,
): string | null {
  if (!validDate(input.from_date) || !validDate(input.to_date))
    return "Choose valid start and end dates.";
  if (input.from_date > input.to_date) return "Start date must not follow end date.";
  if (input.to_date >= config.today) return "Choose completed days before today in IST.";
  if (
    (Date.parse(input.to_date) - Date.parse(input.from_date)) / 86400000 + 1 >
    config.max_range_days
  )
    return `Choose a range of at most ${config.max_range_days} calendar days.`;
  if (!Object.hasOwn(POLICY_TEXT, input.replacement_policy))
    return "Choose a valid replacement policy.";
  return null;
}
