export type HolidaySeason = 'default' | 'halloween';

// Seasons recur every year. Dates are America/Los_Angeles midnights; `end` is
// exclusive, so Halloween's `end` of Nov 1 makes the season run through the end
// of Oct 31. Oct 15 – Nov 1 is always in PDT (UTC−07; DST ends at 2am on the
// first Sunday of November, never before Nov 1 midnight), so a fixed offset is
// safe. A season that spans New Year would need extra handling.
// Add future campaigns here; the hook does not need holiday-specific logic.
const seasons: ReadonlyArray<{
  variant: Exclude<HolidaySeason, 'default'>;
  start: { month: number; day: number }; // month is 1-based
  end: { month: number; day: number };
}> = [
  {
    variant: 'halloween',
    start: { month: 10, day: 15 },
    end: { month: 11, day: 1 },
  },
];

const pad = (n: number) => String(n).padStart(2, '0');
const toTime = (year: number, { month, day }: { month: number; day: number }) =>
  Date.parse(`${year}-${pad(month)}-${pad(day)}T00:00:00-07:00`);

// Concrete windows for the years surrounding `now`, so boundaries roll over
// into next year's season.
function getSeasonWindows(now: number) {
  const year = new Date(now).getUTCFullYear();
  return [year - 1, year, year + 1].flatMap((y) =>
    seasons.map(({ variant, start, end }) => ({
      variant,
      start: toTime(y, start),
      end: toTime(y, end),
    }))
  );
}

export function getHolidaySeason(now = Date.now()): HolidaySeason {
  return (
    getSeasonWindows(now).find(({ start, end }) => now >= start && now < end)
      ?.variant ?? 'default'
  );
}

export function getNextHolidaySeasonBoundary(now: number): number | undefined {
  return getSeasonWindows(now)
    .flatMap(({ start, end }) => [start, end])
    .filter((time) => time > now)
    .sort((a, b) => a - b)[0];
}
