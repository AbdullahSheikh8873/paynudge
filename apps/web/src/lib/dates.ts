// Dates as the API sends them: "2026-12-24" (a calendar date) or an ISO timestamp in UTC.
// Shown in UTC, so a due date never moves a day with the server's time zone.

const dateFormat = new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: "UTC" });

/** "2026-12-24" -> "24 Dec 2026". */
export function formatDate(value: string): string {
  return dateFormat.format(new Date(value));
}

/** Today's date in UTC as "YYYY-MM-DD", the API's default issue date. */
export function todayUtc(now = new Date()): string {
  return now.toISOString().slice(0, 10);
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/** A real calendar date in the "YYYY-MM-DD" form of `<input type="date">`. */
export function isIsoDate(value: string): boolean {
  if (!ISO_DATE.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(value);
}
