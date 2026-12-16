import { FC } from 'react';
import { CopyableToken } from '../CopyableToken';
import { styles, getSwatchBarStyle } from './TokenCardGrid.styles';

export namespace TokenCardGrid {
  export interface Row {
    token: string;
    frontendToken: string;
    role: string;
    usedBy: string[];
    hex?: string;
    value?: string;
    alias?: string;
  }

  export interface Props {
    rows: Row[];
  }
}

const titleFromToken = (token: string) =>
  token
    .split('.')
    .slice(1)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ');

export const TokenCardGrid: FC<TokenCardGrid.Props> = ({ rows }) => (
  <div style={styles.grid}>
    {rows.map((row) => (
      <div key={row.token} style={styles.card}>
        <div style={styles.cardBody}>
          <p style={styles.title}>{titleFromToken(row.token)}</p>
          <div style={styles.tokenList}>
            <CopyableToken
              text={row.hex ?? row.value ?? ''}
              style={{ display: 'flex' }}
            />
            {row.alias && (
              <CopyableToken text={row.alias} style={{ display: 'flex' }} />
            )}
            <CopyableToken text={row.token} style={{ display: 'flex' }} />
            <CopyableToken
              text={row.frontendToken}
              style={{ display: 'flex' }}
            />
          </div>
          <p style={styles.role}>{row.role}</p>
          <p style={styles.usedBy}>
            <strong>Used by:</strong> {row.usedBy.join(', ')}
          </p>
        </div>
        {row.hex && <div style={getSwatchBarStyle(row.hex)} />}
      </div>
    ))}
  </div>
);
