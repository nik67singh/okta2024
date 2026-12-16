import { SxProps, Theme } from '@mui/material';
import {
  BorderColorPrimaryControl,
  TypographyColorInverse,
  TypographyWeightHeading,
  BorderRadiusTight,
} from '@okta/odyssey-design-tokens';

// Sizes are in `em` so the badge scales with the text around it.
export const styles: Record<string, SxProps<Theme>> = {
  badge: {
    display: 'inline-flex',
    alignItems: 'center',
    flexShrink: 0,
    // When placed inline in text, center on the surrounding line. Ignored in flex/grid.
    verticalAlign: 'middle',
    backgroundColor: BorderColorPrimaryControl,
    color: TypographyColorInverse,
    fontSize: '0.7em',
    fontWeight: TypographyWeightHeading,
    lineHeight: 1,
    borderRadius: BorderRadiusTight,
    padding: '0.3em 0.55em',
    whiteSpace: 'nowrap',
  },
};
