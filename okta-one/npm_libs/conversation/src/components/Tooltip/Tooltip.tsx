'use client';

import {
  FC,
  ReactElement,
  cloneElement,
  useEffect,
  useLayoutEffect,
  useRef,
} from 'react';
import { getAnchorPoint, injectTooltipCss } from './Tooltip.styles';

export namespace Tooltip {
  export type Position = 'top' | 'bottom' | 'left' | 'right';

  export interface Props {
    label: string;
    position?: Position;
    hasArrow?: boolean;
    children: ReactElement;
  }
}

export const Tooltip: FC<Tooltip.Props> = ({
  label,
  position = 'bottom',
  hasArrow = false,
  children,
}) => {
  useLayoutEffect(() => injectTooltipCss(), []);

  const anchorRef = useRef<HTMLElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);

  // Attach mouse listeners via effect so no ref is accessed during render
  useEffect(() => {
    const anchor = anchorRef.current;
    if (!anchor) return;

    const show = (e: MouseEvent) => {
      const popover = popoverRef.current;
      if (!popover) return;
      const rect = (e.currentTarget as HTMLElement).getBoundingClientRect();
      const { top, left } = getAnchorPoint(rect, position);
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

    anchor.addEventListener('mouseenter', show);
    anchor.addEventListener('mouseleave', hide);
    return () => {
      anchor.removeEventListener('mouseenter', show);
      anchor.removeEventListener('mouseleave', hide);
    };
  }, [position]);

  return (
    <>
      {cloneElement(children, { ref: anchorRef })}
      <div
        ref={popoverRef}
        popover="manual"
        className="popover-tooltip"
        data-position={position}
        data-arrow={hasArrow || undefined}
      >
        {label}
      </div>
    </>
  );
};
