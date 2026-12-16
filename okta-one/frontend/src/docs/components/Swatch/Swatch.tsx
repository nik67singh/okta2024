import { CSSProperties, FC } from 'react';
import { CopyableToken } from '../CopyableToken';
import { styles, getSwatchChipStyle } from './Swatch.styles';

export namespace Swatch {
  export interface Props {
    hex: string;
    style?: CSSProperties;
  }
}

export const Swatch: FC<Swatch.Props> = ({ hex, style }) => (
  <CopyableToken text={hex} style={style}>
    <span style={styles.wrapper}>
      <span style={getSwatchChipStyle(hex)} />
      {hex}
    </span>
  </CopyableToken>
);
