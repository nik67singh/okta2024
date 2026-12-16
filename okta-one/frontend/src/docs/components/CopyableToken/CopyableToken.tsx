import { CSSProperties, FC, ReactNode, useCallback, useState } from 'react';
import { CopyIcon, CheckIcon } from '@okta/odyssey-react-mui/icons';
import { styles } from './CopyableToken.styles';

export namespace CopyableToken {
  export interface Props {
    text: string;
    children?: ReactNode;
    style?: CSSProperties;
  }
}

export const CopyableToken: FC<CopyableToken.Props> = ({
  text,
  children,
  style,
}) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = useCallback(async () => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }, [text]);

  return (
    <button
      type="button"
      onClick={handleCopy}
      title={`Copy "${text}"`}
      style={{ ...styles.button, ...style }}
    >
      {copied ? (
        <CheckIcon sx={{ fontSize: '0.9em', flexShrink: 0 }} />
      ) : (
        <CopyIcon sx={{ fontSize: '0.9em', flexShrink: 0 }} />
      )}
      {children ?? <code>{text}</code>}
    </button>
  );
};
