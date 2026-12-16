import { FC } from 'react';
import { CopyableToken } from '../CopyableToken';
import { Swatch } from '../Swatch';

export namespace HueSwatchTable {
  export interface Step {
    figmaToken: string;
    frontendToken: string;
    hex: string;
  }

  export interface Props {
    steps: Step[];
  }
}

export const HueSwatchTable: FC<HueSwatchTable.Props> = ({ steps }) => (
  <table>
    <thead>
      <tr>
        <th>Color</th>
        <th>Figma token</th>
        <th>Frontend token (@okta/odyssey-design-tokens)</th>
      </tr>
    </thead>
    <tbody>
      {steps.map(({ figmaToken, frontendToken, hex }) => (
        <tr key={figmaToken}>
          <td>
            <Swatch hex={hex} />
          </td>
          <td>
            <CopyableToken text={figmaToken} />
          </td>
          <td>
            <CopyableToken text={frontendToken} />
          </td>
        </tr>
      ))}
    </tbody>
  </table>
);
