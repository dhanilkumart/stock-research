/** Endpoint calendar snapshot reviewed 2026-12-01; never infer prices from this calendar.
 * NSE sources: CMTR54757 (2023), CMTR57285 (Bakri Id revision),
 * nseindia.in/resources/exchange-communication-holidays (2026, incl Jan 15),
 * CMTR72349 (2026 budget Sunday). Muhurat sessions are published by NSE.
 * Unknown years require manual date selection rather than a guessed default.
 */
const CLOSED: Record<string, Set<string>> = {
  "2023": new Set([
    "01-26",
    "03-07",
    "03-30",
    "04-04",
    "04-07",
    "04-14",
    "05-01",
    "06-29",
    "08-15",
    "09-19",
    "10-02",
    "10-24",
    "11-14",
    "11-27",
    "12-25",
  ]),
  "2026": new Set([
    "01-15",
    "01-26",
    "03-03",
    "03-26",
    "03-31",
    "04-03",
    "04-14",
    "05-01",
    "05-28",
    "06-26",
    "09-14",
    "10-02",
    "10-20",
    "11-10",
    "11-24",
    "12-25",
  ]),
};
const EXTRA = new Set(["2023-11-12", "2026-02-01", "2026-11-08"]);
export const istToday = (now = new Date()) =>
  new Date(now.getTime() + 330 * 60000).toISOString().slice(0, 10);
function session(date: Date): boolean | null {
  const iso = date.toISOString().slice(0, 10);
  const holidays = CLOSED[iso.slice(0, 4)];
  if (!holidays) return null;
  return (
    EXTRA.has(iso) ||
    (date.getUTCDay() !== 0 && date.getUTCDay() !== 6 && !holidays.has(iso.slice(5)))
  );
}
export function collectionDefaults(now = new Date()): { from: string; to: string } | null {
  const end = new Date(`${istToday(now)}T00:00:00Z`);
  end.setUTCDate(end.getUTCDate() - 1); // Backend deliberately excludes all current-day bars.
  for (let i = 0; i < 15; i++, end.setUTCDate(end.getUTCDate() - 1)) {
    const available = session(end);
    if (available === null) return null;
    if (available) break;
  }
  const start = new Date(end);
  start.setUTCFullYear(start.getUTCFullYear() - 3);
  for (let i = 0; i < 15; i++, start.setUTCDate(start.getUTCDate() + 1)) {
    const available = session(start);
    if (available === null) return null;
    if (available)
      return { from: start.toISOString().slice(0, 10), to: end.toISOString().slice(0, 10) };
  }
  return null;
}
