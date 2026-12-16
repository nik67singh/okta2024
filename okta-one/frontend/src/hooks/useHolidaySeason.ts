'use client';

import { useEffect, useState } from 'react';
import {
  getHolidaySeason,
  getNextHolidaySeasonBoundary,
  type HolidaySeason,
} from '@/lib/holidaySeason';

export function useHolidaySeason(): HolidaySeason {
  // Keep server and first client render identical.
  const [variant, setVariant] = useState<HolidaySeason>('default');

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const refresh = () => {
      clearTimeout(timer);
      const now = Date.now();
      setVariant(getHolidaySeason(now));
      const nextBoundary = getNextHolidaySeasonBoundary(now);
      if (nextBoundary !== undefined) {
        // Long browser timeouts are limited to a signed 32-bit millisecond value.
        timer = setTimeout(
          refresh,
          Math.min(nextBoundary - now, 2_147_483_647)
        );
      }
    };
    refresh();
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
    return () => {
      clearTimeout(timer);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, []);

  return variant;
}
