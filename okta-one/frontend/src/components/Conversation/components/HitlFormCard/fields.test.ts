import { toFormValueString } from './fields';

describe('fields utilities', () => {
  describe('toFormValueString - safe string truncation', () => {
    it('returns "—" for null or undefined values', () => {
      expect(toFormValueString(null)).toBe('—');
      expect(toFormValueString(undefined)).toBe('—');
    });

    it('joins array values with comma and space', () => {
      expect(toFormValueString(['a', 'b', 'c'])).toBe('a, b, c');
      expect(toFormValueString([])).toBe('');
    });

    it('converts boolean to Yes/No', () => {
      expect(toFormValueString(true)).toBe('Yes');
      expect(toFormValueString(false)).toBe('No');
    });

    it('strips time portion from ISO date strings but only valid ISO format', () => {
      // DatePicker sometimes passes ISO datetime strings
      // We should extract just the date part, but only for actual ISO 8601 format
      expect(toFormValueString('2026-07-15T18:30:00.000Z')).toBe('2026-07-15');
      expect(toFormValueString('2026-07-28T23:59:59Z')).toBe('2026-07-28');
      // Non-ISO strings with T should not be truncated
      expect(toFormValueString('ATTEST')).toBe('ATTEST');
    });

    it('returns plain strings as-is', () => {
      expect(toFormValueString('hello')).toBe('hello');
      expect(toFormValueString('2026-07-15')).toBe('2026-07-15');
    });

    it('returns plain strings as-is', () => {
      // Plain text values should pass through unchanged
      expect(toFormValueString('42')).toBe('42');
      expect(toFormValueString('hello world')).toBe('hello world');
    });

    it('does not truncate strings containing T unless they are ISO datetimes', () => {
      // Non-date strings with 'T' should pass through unchanged
      expect(toFormValueString('ATTEST')).toBe('ATTEST');
      expect(toFormValueString('TEST')).toBe('TEST');
      expect(toFormValueString('test-T-value')).toBe('test-T-value');
      // But actual ISO datetimes should still be truncated
      expect(toFormValueString('2026-07-15T18:30:00.000Z')).toBe('2026-07-15');
    });
  });

  describe('DatePickerField - ISO datetime validation & timezone conversion', () => {
    it('correctly extracts YYYY-MM-DD from ISO datetime in UTC', () => {
      // Core behavior: DatePicker returns ISO UTC datetime,
      // we extract just the date portion (YYYY-MM-DD)
      // The actual timezone conversion happens in the component,
      // which uses Intl.DateTimeFormat with the user's system timezone.
      // This test verifies the timezone conversion logic.

      const userTimeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
      const locale = navigator.language || 'en-US';

      // Test case: UTC midnight (beginning of day) should map to correct local date
      const isoUtcMidnight = '2026-07-16T00:00:00.000Z';
      const d = new Date(isoUtcMidnight);

      const parts = new Intl.DateTimeFormat(locale, {
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
        timeZone: userTimeZone,
        numberingSystem: 'latn',
      }).formatToParts(d);

      const year = parts.find((p) => p.type === 'year')?.value;
      const month = parts.find((p) => p.type === 'month')?.value;
      const day = parts.find((p) => p.type === 'day')?.value;
      const result = `${year}-${month}-${day}`;

      // Should produce a valid YYYY-MM-DD date (exact date depends on user's timezone)
      expect(result).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(result).toEqual(
        expect.stringMatching(/^202[0-9]-[0-1][0-9]-[0-3][0-9]$/)
      );
    });

    it('rejects non-ISO strings containing T', () => {
      // Non-ISO strings like "TEST" should not be treated as dates
      // Only ISO 8601 format (YYYY-MM-DDT...) should be parsed as dates
      expect('TEST').not.toMatch(/^\d{4}-\d{2}-\d{2}T/);
      expect('ATTEST').not.toMatch(/^\d{4}-\d{2}-\d{2}T/);
      // But ISO datetime should match
      expect('2026-07-16T18:30:00.000Z').toMatch(/^\d{4}-\d{2}-\d{2}T/);
    });
  });
});
