import { SxProps, Theme } from '@mui/material';
import {
  BorderColorDisplay,
  Spacing2,
  Spacing3,
  Spacing4,
  TypographyColorHeading,
  TypographyColorSubordinate,
} from '@okta/odyssey-design-tokens';

// Tuned so the vertical guide passes through the centre of the bullets
// and the bullet sits on the first-line cap of each step title.
const MARKER_SIZE = '10px';
const MARKER_OFFSET_TOP = '0.45em';

export const styles: Record<string, SxProps<Theme>> = {
  root: {
    display: 'flex',
    flexDirection: 'column',
    alignSelf: 'flex-start',
    gap: Spacing2,
    width: '100%',

    // Clickable "Thinking" header — native <button> styled here
    '& .thinking-toggle': {
      display: 'inline-flex',
      alignItems: 'center',
      gap: Spacing2,
      alignSelf: 'flex-start',
      background: 'none',
      border: 'none',
      padding: 0,
      margin: 0,
      cursor: 'pointer',
      color: TypographyColorSubordinate,
      font: 'inherit',
    },
    '& .thinking-toggle:focus-visible': {
      outline: '2px solid currentColor',
      outlineOffset: 2,
      borderRadius: 2,
    },
    '& .thinking-toggle__label': {
      fontSize: '0.9375rem',
      fontWeight: 500,
      lineHeight: 1.4,
    },
    '& .thinking-toggle__chevron': {
      fontSize: '1.125rem',
      transition: 'transform 150ms ease',
    },
    '& .thinking-toggle[data-open] .thinking-toggle__chevron': {
      transform: 'rotate(180deg)',
    },
  },

  // Timeline: each step is a row with an open-circle marker on the left,
  // connected to the next marker by a 1px vertical line segment. The last
  // step has no line below it.
  timeline: {
    display: 'flex',
    flexDirection: 'column',
    gap: Spacing4,
    paddingBlockStart: Spacing2,

    '& .thinking-step': {
      position: 'relative',
      display: 'flex',
      alignItems: 'flex-start',
      gap: Spacing3,
    },
    // Vertical connector that runs from the bottom of this marker to the
    // top of the next one. Hidden on the last step so the line terminates
    // with the final bullet.
    '& .thinking-step:not(:last-child)::after': {
      content: '""',
      position: 'absolute',
      // Sit centred on the bullet column. marker is 10px wide, start at 4.5px.
      insetInlineStart: `calc(${MARKER_SIZE} / 2 - 0.5px)`,
      top: `calc(${MARKER_OFFSET_TOP} + ${MARKER_SIZE})`,
      bottom: `calc(-1 * ${Spacing4})`,
      width: '1px',
      background: BorderColorDisplay,
    },
    '& .thinking-step__marker': {
      flexShrink: 0,
      width: MARKER_SIZE,
      height: MARKER_SIZE,
      marginBlockStart: MARKER_OFFSET_TOP,
      borderRadius: '50%',
      border: `1px solid ${BorderColorDisplay}`,
      boxSizing: 'border-box',
      // Transparent centre so it reads as an open ring on any background.
      background: 'transparent',
    },
    '& .thinking-step__title': {
      fontStyle: 'italic',
      color: TypographyColorHeading,
      margin: 0,
      lineHeight: 1.55,
    },
  },
};
