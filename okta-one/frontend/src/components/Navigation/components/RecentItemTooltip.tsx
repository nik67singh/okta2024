'use client';

import { FC, useEffect, useLayoutEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import {
  getAnchorPoint,
  injectTooltipCss,
} from '@/components/Tooltip/Tooltip.styles';

export namespace RecentItemTooltip {
  export interface Props {
    label: string;
  }
}

export const RecentItemTooltip: FC<RecentItemTooltip.Props> = ({ label }) => {
  useLayoutEffect(() => injectTooltipCss(), []);

  const anchorRef = useRef<HTMLSpanElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const anchor = anchorRef.current;
    if (!anchor) return;
    const navItem = anchor.closest('li');
    if (!navItem) return;

    const show = () => {
      const popover = popoverRef.current;
      if (!popover) return;
      const { top, left } = getAnchorPoint(
        navItem.getBoundingClientRect(),
        'right'
      );
      popover.style.top = `${top}px`;
      popover.style.left = `${left}px`;
      try {
        popover.showPopover();
      } catch {}
    };

    const hide = () => {
      try {
        popoverRef.current?.hidePopover();
      } catch {}
    };

    navItem.addEventListener('mouseenter', show);
    navItem.addEventListener('mouseleave', hide);
    return () => {
      navItem.removeEventListener('mouseenter', show);
      navItem.removeEventListener('mouseleave', hide);
    };
  }, []);

  return (
    <span ref={anchorRef} style={{ display: 'none' }}>
      {typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={popoverRef}
            popover="manual"
            className="popover-tooltip"
            data-position="right"
            data-arrow=""
          >
            {label}
          </div>,
          document.body
        )}
    </span>
  );
};
