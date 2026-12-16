import {
  getHolidaySeason,
  getNextHolidaySeasonBoundary,
} from '@/lib/holidaySeason';

// Los Angeles is UTC−07 (PDT) for every date in the Halloween window.
const la = (isoLocal: string) => Date.parse(`${isoLocal}-07:00`);

describe('getHolidaySeason', () => {
  it.each([2026, 2027, 2028])('starts on Oct 15 in %i', (year) => {
    expect(getHolidaySeason(la(`${year}-10-14T23:59:59.999`))).toBe('default');
    expect(getHolidaySeason(la(`${year}-10-15T00:00:00.000`))).toBe(
      'halloween'
    );
  });

  it.each([2026, 2027, 2028])('ends after Oct 31, not on it, in %i', (year) => {
    expect(getHolidaySeason(la(`${year}-10-31T00:00:00.000`))).toBe(
      'halloween'
    );
    expect(getHolidaySeason(la(`${year}-10-31T23:59:59.999`))).toBe(
      'halloween'
    );
    expect(getHolidaySeason(la(`${year}-11-01T00:00:00.000`))).toBe('default');
  });

  it.each(Array.from({ length: 17 }, (_, i) => 15 + i))(
    'is halloween all day on Oct %i',
    (day) => {
      expect(getHolidaySeason(la(`2026-10-${day}T00:00:00.000`))).toBe(
        'halloween'
      );
      expect(getHolidaySeason(la(`2026-10-${day}T12:00:00.000`))).toBe(
        'halloween'
      );
      expect(getHolidaySeason(la(`2026-10-${day}T23:59:59.999`))).toBe(
        'halloween'
      );
    }
  );

  it.each([
    '2026-01-01T12:00:00.000',
    '2026-06-15T12:00:00.000',
    '2026-10-01T12:00:00.000',
    '2026-10-14T12:00:00.000',
    '2026-11-01T12:00:00.000',
    '2026-12-31T23:59:59.999',
  ])('is default outside the season at %s', (date) => {
    expect(getHolidaySeason(la(date))).toBe('default');
  });

  it('defaults to the current time', () => {
    jest.useFakeTimers().setSystemTime(la('2026-10-20T12:00:00.000'));
    expect(getHolidaySeason()).toBe('halloween');
    jest.useRealTimers();
  });
});

describe('getNextHolidaySeasonBoundary', () => {
  it('returns the next start before the season', () => {
    expect(getNextHolidaySeasonBoundary(la('2026-10-01T12:00:00.000'))).toBe(
      la('2026-10-15T00:00:00.000')
    );
  });

  it('returns Nov 1 midnight during the season', () => {
    expect(getNextHolidaySeasonBoundary(la('2026-10-20T12:00:00.000'))).toBe(
      la('2026-11-01T00:00:00.000')
    );
  });

  it('rolls over to next year after the season', () => {
    expect(getNextHolidaySeasonBoundary(la('2026-11-01T00:00:00.000'))).toBe(
      la('2027-10-15T00:00:00.000')
    );
  });
});
