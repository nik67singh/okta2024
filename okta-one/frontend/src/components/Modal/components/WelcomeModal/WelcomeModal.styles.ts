import { SxProps, Theme } from '@mui/material';
import {
  Spacing4,
  TypographyFamilyAeonik,
  TypographyColorSubordinate,
  TypographyWeightBodyBold,
  TypographyStyleNormal,
  Spacing2,
} from '@okta/odyssey-design-tokens';

export const styles: Record<string, SxProps<Theme>> = {
  closeButton: {
    position: 'absolute',
    top: Spacing4,
    right: Spacing4,
  },
  content: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    textAlign: 'center',
    gap: Spacing4,
    paddingBottom: Spacing4,
  },
  body: {
    textAlign: 'center',
    width: '100%',
    color: TypographyColorSubordinate,
    p: {
      fontWeight: TypographyWeightBodyBold,
    },
  },
  list: {
    width: 'fit-content',
    margin: `${Spacing2} auto ${Spacing4} auto`,
    textAlign: 'left',
    fontFamily: TypographyFamilyAeonik,
    fontWeight: TypographyStyleNormal,
    lineHeight: '2rem',
  },
  footer: {
    display: 'flex',
    justifyContent: 'flex-end',
  },
};
