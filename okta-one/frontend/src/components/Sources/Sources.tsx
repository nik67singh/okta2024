'use client';

import { FC, useCallback, useId, useRef } from 'react';
import { Box, Link, Support } from '@okta/odyssey-react-mui';
import { LinkIcon } from '@okta/odyssey-react-mui/icons';
import { toSafeNavigationUrl } from '@/lib/safeNavigationUrl';
import {
  arrowStyle,
  popoverContentStyles,
  popoverStyle,
  styles,
  triggerStyle,
} from './Sources.styles';

export namespace Sources {
  export interface Props {
    sources: Source[];
  }
}

export const Sources: FC<Sources.Props> = ({ sources }) => {
  const popoverId = useId();
  const triggerRef = useRef<HTMLSpanElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const updatePosition = useCallback(() => {
    if (!triggerRef.current || !popoverRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    popoverRef.current.style.left = `${rect.left + rect.width / 2}px`;
    popoverRef.current.style.top = `${rect.top}px`;
  }, []);

  const handleMouseEnter = useCallback(() => {
    if (closeTimerRef.current) {
      clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    updatePosition();
    popoverRef.current?.showPopover();
  }, [updatePosition]);

  const handleMouseLeave = useCallback(() => {
    closeTimerRef.current = setTimeout(() => {
      popoverRef.current?.hidePopover();
    }, 150);
  }, []);

  const safeSources = sources
    .map((source) => {
      const safeUrl = toSafeNavigationUrl(source.uri);
      if (!safeUrl) return null;
      return { ...source, safeUrl };
    })
    .filter(
      (source): source is Source & { safeUrl: string } => source !== null
    );

  if (!safeSources.length) return null;

  const count = safeSources.length;
  const label = count === 1 ? '1 source' : `${count} sources`;

  return (
    <Box sx={styles.root}>
      <LinkIcon />
      <Support component="span">
        Referenced from{' '}
        <span
          ref={triggerRef}
          style={triggerStyle}
          onMouseEnter={handleMouseEnter}
          onMouseLeave={handleMouseLeave}
        >
          {label}
        </span>
      </Support>
      <div
        ref={popoverRef}
        id={popoverId}
        popover="manual"
        style={popoverStyle}
        onMouseEnter={handleMouseEnter}
        onMouseLeave={handleMouseLeave}
      >
        <Box sx={popoverContentStyles}>
          {safeSources.map((source, index) => {
            const key = `${source.uri}-${index}`;
            return (
              <Link
                key={key}
                href={source.safeUrl}
                target="_blank"
                rel="noopener noreferrer"
                variant="monochrome"
              >
                {source.title}
              </Link>
            );
          })}
        </Box>
        <div style={arrowStyle} />
      </div>
    </Box>
  );
};
