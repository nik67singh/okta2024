import {
  HueNeutral900,
  HueNeutralWhite,
  BorderRadiusMain,
  TypographyFamilyBody,
  TypographyWeightBody,
} from '@okta/odyssey-design-tokens';

export const TOOLTIP_CSS_ID = 'popover-tooltip-styles';

export const GAP = 8;

export function getAnchorPoint(
  rect: DOMRect,
  position: 'top' | 'bottom' | 'left' | 'right'
): { top: number; left: number } {
  switch (position) {
    case 'bottom':
      return { top: rect.bottom + GAP, left: rect.left + rect.width / 2 };
    case 'top':
      return { top: rect.top - GAP, left: rect.left + rect.width / 2 };
    case 'left':
      return { top: rect.top + rect.height / 2, left: rect.left - GAP };
    case 'right':
      return { top: rect.top + rect.height / 2, left: rect.right + GAP };
  }
}

export function injectTooltipCss(): void {
  if (document.getElementById(TOOLTIP_CSS_ID)) return;
  const el = document.createElement('style');
  el.id = TOOLTIP_CSS_ID;
  el.textContent = tooltipCss;
  document.head.appendChild(el);
}

export const tooltipCss = `
  .popover-tooltip {
    inset: unset;
    margin: 0;
    padding: 5px 10px;
    background-color: ${HueNeutral900};
    color: ${HueNeutralWhite};
    border: none;
    border-radius: ${BorderRadiusMain};
    font-size: 0.75rem;
    font-family: ${TypographyFamilyBody};
    font-weight: ${TypographyWeightBody};
    overflow: visible;
    white-space: nowrap;
    transition: opacity 0.15s ease, transform 0.15s ease;
  }
  .popover-tooltip[data-position="bottom"] { transform: translateX(-50%); }
  .popover-tooltip[data-position="top"]    { transform: translate(-50%, -100%); }
  .popover-tooltip[data-position="left"]   { transform: translate(-100%, -50%); }
  .popover-tooltip[data-position="right"]  { transform: translateY(-50%); }

  .popover-tooltip::before {
    content: '';
    position: absolute;
    border: 6px solid transparent;
    display: none;
  }
  .popover-tooltip[data-arrow]::before { display: block; }
  .popover-tooltip[data-arrow][data-position="bottom"]::before {
    bottom: 100%; left: 50%;
    transform: translateX(-50%);
    border-bottom-color: ${HueNeutral900};
  }
  .popover-tooltip[data-arrow][data-position="top"]::before {
    top: 100%; left: 50%;
    transform: translateX(-50%);
    border-top-color: ${HueNeutral900};
  }
  .popover-tooltip[data-arrow][data-position="left"]::before {
    left: 100%; top: 50%;
    transform: translateY(-50%);
    border-left-color: ${HueNeutral900};
  }
  .popover-tooltip[data-arrow][data-position="right"]::before {
    right: 100%; top: 50%;
    transform: translateY(-50%);
    border-right-color: ${HueNeutral900};
  }

  @starting-style {
    .popover-tooltip[data-position="bottom"]:popover-open {
      opacity: 0;
      transform: translateX(-50%) translateY(-4px);
    }
    .popover-tooltip[data-position="top"]:popover-open {
      opacity: 0;
      transform: translate(-50%, calc(-100% + 4px));
    }
    .popover-tooltip[data-position="left"]:popover-open {
      opacity: 0;
      transform: translate(calc(-100% + 4px), -50%);
    }
    .popover-tooltip[data-position="right"]:popover-open {
      opacity: 0;
      transform: translate(4px, -50%);
    }
  }
`;
