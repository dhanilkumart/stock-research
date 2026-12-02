import { createServerFn } from "@tanstack/react-start";
import { z } from "zod";

const stockId = z.string().uuid();
const isoDate = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/)
  .refine((date) => {
    const parsed = new Date(`${date}T00:00:00Z`);
    return !Number.isNaN(parsed.getTime()) && parsed.toISOString().slice(0, 10) === date;
  }, "Invalid date");
export const performanceInput = z
  .object({
    from: isoDate,
    to: isoDate,
    operator: z.enum(["gt", "gte", "lt", "lte", "between"]),
    value: z.number().finite(),
    value2: z.number().finite().nullable(),
    industry: z.string().max(200),
    listing_status: z.enum(["all", "active", "suspended", "delisted"]),
    min_price: z.number().finite().nonnegative().nullable(),
    max_price: z.number().finite().nonnegative().nullable(),
  })
  .refine((q) => q.from < q.to, "Start date must precede end date")
  .refine(
    (q) => q.min_price == null || q.max_price == null || q.min_price <= q.max_price,
    "Invalid price range",
  );

export const listStocks = createServerFn({ method: "GET" }).handler(async () => {
  const queries = await import("./stock-queries.server");
  return queries.stockList();
});
export const readDateBounds = createServerFn({ method: "GET" }).handler(async () => {
  const queries = await import("./stock-queries.server");
  return queries.dateBounds();
});
export const readHistory = createServerFn({ method: "GET" })
  .validator(stockId)
  .handler(async ({ data }) => {
    const queries = await import("./stock-queries.server");
    return queries.priceHistory(data);
  });
export const readQvt = createServerFn({ method: "GET" })
  .validator(stockId)
  .handler(async ({ data }) => {
    const queries = await import("./stock-queries.server");
    return queries.qvt(data);
  });
export const readSwot = createServerFn({ method: "GET" })
  .validator(stockId)
  .handler(async ({ data }) => {
    const queries = await import("./stock-queries.server");
    return queries.swot(data);
  });
export const screenPerformance = createServerFn({ method: "GET" })
  .validator(performanceInput)
  .handler(async ({ data }) => {
    const queries = await import("./stock-queries.server");
    return queries.performance(data);
  });

const collectionInput = z
  .object({
    stock_id: stockId,
    from_date: isoDate,
    to_date: isoDate,
    replacement_policy: z.enum(["reject", "replace-breeze", "replace-any"]).default("reject"),
  })
  .strict()
  .refine((q) => q.from_date <= q.to_date, "Invalid date range");

export const startHistoricalCollection = createServerFn({ method: "POST" })
  .validator(collectionInput)
  .handler(async ({ data }) => {
    const local = await import("./breeze-local.server");
    return local.prepareLocalCollection(data);
  });

export const readHistoricalCollection = createServerFn({ method: "GET" })
  .validator(stockId)
  .handler(async ({ data }) => {
    const local = await import("./breeze-local.server");
    return local.readLocalCollection(data);
  });

export const resumeHistoricalCollection = createServerFn({ method: "POST" })
  .validator(stockId)
  .handler(async ({ data }) => {
    const local = await import("./breeze-local.server");
    return local.resumeLocalCollection(data);
  });

export const readHistoricalCollectionConfig = createServerFn({ method: "GET" }).handler(
  async () => {
    const local = await import("./breeze-local.server");
    return local.historicalCollectionConfig();
  },
);
