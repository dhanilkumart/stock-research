import { useEffect, useRef, useState } from "react";
import { z } from "zod";
import {
  fetchCollectionConfig,
  publishStockImport,
  readCollection,
  resumeCollection,
  startCollection,
} from "@/data/stock-data-source";
import {
  ACTIVE,
  validateCollection,
  type CollectionConfig,
  type CollectionInput,
  type LocalOperation,
} from "@/lib/collection";

const referenceSchema = z.object({
  version: z.literal(1),
  input: z.object({
    stock_id: z.string().uuid(),
    from_date: z.string(),
    to_date: z.string(),
    replacement_policy: z.enum(["reject", "replace-breeze", "replace-any"]),
  }),
  operationId: z.string().uuid().optional(),
  pending: z.boolean(),
});
type Reference = z.infer<typeof referenceSchema>;
export const collectionReferenceKey = (id: string) => `stock-research:collection:${id}`;
export function useHistoricalCollection(stockId: string, symbol: string) {
  const [config, setConfig] = useState<CollectionConfig | null>(null);
  const [reference, setReference] = useState<Reference | null>(null);
  const [operation, setOperation] = useState<LocalOperation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [storageReady, setStorageReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [pollVersion, setPollVersion] = useState(0);
  const mounted = useRef(false);
  const busyRef = useRef(false);
  const generation = useRef(0);
  const key = collectionReferenceKey(stockId);
  const readReference = () => {
    const raw = localStorage.getItem(key);
    if (!raw) return null;
    const result = referenceSchema.parse(JSON.parse(raw));
    if (result.input.stock_id !== stockId) throw new Error("Wrong stock reference");
    return result;
  };
  const save = (value: Reference) => {
    localStorage.setItem(key, JSON.stringify(value));
    if (mounted.current) setReference(value);
  };
  useEffect(() => {
    mounted.current = true;
    try {
      const probe = `${key}:storage-test`;
      localStorage.setItem(probe, "1");
      localStorage.removeItem(probe);
      setReference(readReference());
      setStorageReady(true);
    } catch {
      setError(
        "Browser storage is unavailable or its collection reference is damaged. Review it before starting another request.",
      );
    }
    fetchCollectionConfig()
      .then((value) => {
        if (mounted.current) setConfig(value);
      })
      .catch(() => {
        if (mounted.current) setError("Couldn't read collection configuration.");
      });
    const changed = (event: StorageEvent) => {
      if (event.key !== key) return;
      generation.current++;
      try {
        setReference(readReference());
        setOperation(null);
      } catch {
        setError("Collection reference changed unexpectedly. Check its status before continuing.");
      }
    };
    window.addEventListener("storage", changed);
    return () => {
      mounted.current = false;
      window.removeEventListener("storage", changed);
    };
  }, [key]); // eslint-disable-line react-hooks/exhaustive-deps

  const enabled = !!config?.enabled && config.supported_symbols.includes(symbol);
  useEffect(() => {
    if (!enabled || !reference?.operationId) return;
    let alive = true;
    const token = generation.current;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const id = reference.operationId;
    const poll = async () => {
      try {
        const result = await readCollection(id);
        if (!alive || token !== generation.current) return;
        if (!result.ok) {
          setError(result.error.message);
          return;
        }
        if (
          result.operation.stock_id !== stockId ||
          result.operation.operation_id !== id ||
          result.operation.replacement_policy !== reference.input.replacement_policy
        ) {
          setError("Operation identity does not match this stock. No further action was taken.");
          return;
        }
        setOperation(result.operation);
        setError(null);
        if (result.operation.status === "completed") publishStockImport(id, stockId);
        if (ACTIVE.has(result.operation.status)) timer = setTimeout(poll, 2000);
      } catch {
        if (alive)
          setError("Couldn't check operation status. Check the existing request before retrying.");
      }
    };
    void poll();
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [enabled, reference?.operationId, reference?.input.replacement_policy, stockId, pollVersion]);

  const action = async (input: CollectionInput, mode: "start" | "recover" | "resume") => {
    if (!enabled || !config || busyRef.current || !storageReady) return;
    const validation = validateCollection(input, config);
    if (validation) {
      setError(validation);
      return;
    }
    if (operation?.status === "attention_required") return;
    if (mode === "resume" && !["prepared", "waiting_retry"].includes(operation?.status ?? ""))
      return;
    if (
      mode === "start" &&
      (reference?.pending ||
        (reference?.operationId && !operation) ||
        (operation && (ACTIVE.has(operation.status) || operation.status === "waiting_retry")))
    )
      return;
    generation.current++;
    busyRef.current = true;
    setBusy(true);
    setError(null);
    try {
      const latest = readReference();
      if (mode === "start" && latest && JSON.stringify(latest) !== JSON.stringify(reference)) {
        setReference(latest);
        setOperation(null);
        return;
      }
      const saved: Reference = mode === "start" ? { version: 1, input, pending: true } : reference!;
      save(saved); // Persist intent before any server call, including an uncertain response.
      const result =
        mode === "resume" && saved.operationId
          ? await resumeCollection(saved.operationId)
          : await startCollection(saved.input);
      if (result.ok) {
        if (
          result.operation.stock_id !== stockId ||
          (saved.operationId && result.operation.operation_id !== saved.operationId) ||
          result.operation.replacement_policy !== saved.input.replacement_policy
        )
          throw new Error("Identity mismatch");
        save({ ...saved, operationId: result.operation.operation_id, pending: false });
        if (mounted.current) setOperation(result.operation);
      } else {
        if (result.operation_id)
          save({ ...saved, operationId: result.operation_id, pending: false });
        if (mounted.current) setError(result.error.message);
      }
    } catch {
      if (mounted.current)
        setError(
          "The request outcome is uncertain. Recover the saved request; do not submit a different one.",
        );
    } finally {
      busyRef.current = false;
      if (mounted.current) {
        setBusy(false);
        setPollVersion((v) => v + 1);
      }
    }
  };
  return {
    config,
    reference,
    operation,
    enabled,
    error,
    busy,
    storageReady,
    checkStatus: () => setPollVersion((v) => v + 1),
    start: (input: CollectionInput) => action(input, "start"),
    recover: () => reference && action(reference.input, "recover"),
    resume: () => reference && action(reference.input, "resume"),
  };
}
