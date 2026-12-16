import { addons } from 'storybook/manager-api';
import { create } from 'storybook/theming';
import {
  PalettePrimaryMain,
  PalettePrimaryDark,
  PalettePrimaryLighter,
  HueNeutralWhite,
  HueNeutral50,
  HueNeutral100,
  HueNeutral200,
  HueNeutral300,
  HueNeutral600,
  HueNeutral700,
  HueNeutral900,
  TypographyFamilyBody,
} from '@okta/odyssey-design-tokens';

addons.setConfig({
  theme: create({
    base: 'light',
    brandTitle: 'Okta One',
    brandImage: '/navigation-logo.svg',
    brandUrl: '/',

    colorPrimary: PalettePrimaryMain,
    colorSecondary: PalettePrimaryMain,

    appBg: HueNeutral50,
    appContentBg: HueNeutralWhite,
    appPreviewBg: HueNeutralWhite,
    appBorderColor: HueNeutral200,

    textColor: HueNeutral900,
    textMutedColor: HueNeutral600,
    barTextColor: HueNeutral700,
    barHoverColor: PalettePrimaryMain,
    barSelectedColor: PalettePrimaryDark,
    barBg: HueNeutralWhite,

    buttonBg: HueNeutral100,
    buttonBorder: HueNeutral300,

    booleanBg: HueNeutral100,
    booleanSelectedBg: PalettePrimaryLighter,

    inputBg: HueNeutralWhite,
    inputBorder: HueNeutral300,
    inputTextColor: HueNeutral900,

    fontBase: TypographyFamilyBody,
  }),
});
