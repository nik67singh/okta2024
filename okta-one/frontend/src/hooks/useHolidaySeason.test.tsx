import { act, renderHook } from '@testing-library/react';
import { useHolidaySeason } from './useHolidaySeason';

afterEach(() => jest.useRealTimers());

it.each([
  ['2026-10-15T06:59:59.000Z', 'default', 'halloween'],
  ['2026-11-01T06:59:59.000Z', 'halloween', 'default'],
])('updates an open page across the boundary at %s', (date, before, after) => {
  jest.useFakeTimers().setSystemTime(new Date(date));
  const { result } = renderHook(() => useHolidaySeason());
  expect(result.current).toBe(before);
  act(() => jest.advanceTimersByTime(1000));
  expect(result.current).toBe(after);
});

it('refreshes the date after a sleeping tab regains focus', () => {
  jest.useFakeTimers().setSystemTime(new Date('2026-10-20T12:00:00Z'));
  const { result } = renderHook(() => useHolidaySeason());
  jest.setSystemTime(new Date('2026-11-01T12:00:00Z'));
  act(() => window.dispatchEvent(new Event('focus')));
  expect(result.current).toBe('default');
});
