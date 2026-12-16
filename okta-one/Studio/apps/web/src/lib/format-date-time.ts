/** The one place Studio formats a timestamp for display (BTGAI-3444): `mm/dd/yyyy, hh:mm AM/PM`,
 * always in UTC so every user sees the same value regardless of browser timezone. */

// An ISO date-time with no `Z` or numeric offset. The Skills API returns timestamps like
// this (naive columns), and `new Date()` would read them as browser-local time and shift them.
const NAIVE_ISO_DATE_TIME =
  /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/;

const dateTimeFormatter = new Intl.DateTimeFormat("en-US", {
  day: "2-digit",
  hour: "2-digit",
  hour12: true,
  minute: "2-digit",
  month: "2-digit",
  timeZone: "UTC",
  year: "numeric",
});

export function getDateTime(date: string | null | undefined) {
  const value = date?.trim();
  if (!value) return null;

  const time = new Date(
    NAIVE_ISO_DATE_TIME.test(value) ? `${value.replace(" ", "T")}Z` : value,
  ).getTime();
  return Number.isNaN(time) ? null : time;
}

export function formatDateTime(
  date: string | null | undefined,
  fallback: string,
) {
  const time = getDateTime(date);
  if (time == null) return fallback;

  return dateTimeFormatter.format(new Date(time));
}
