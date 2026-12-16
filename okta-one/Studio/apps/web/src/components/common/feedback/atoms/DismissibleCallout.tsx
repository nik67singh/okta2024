import type { CSSProperties, ReactNode } from "react";
import { Box, Callout } from "@okta/odyssey-react-mui";
import { CloseIcon } from "@okta/odyssey-react-mui/icons";
import type { CalloutProps } from "@okta/odyssey-react-mui";
import { dismissibleCalloutStyles as styles } from "../DismissibleCallout.styles";

type DismissibleCalloutProps = {
  closeLabel?: string;
  children?: ReactNode;
  linkText?: CalloutProps["linkText"];
  onClose?: () => void;
  onLinkClick?: CalloutProps["onLinkClick"];
  role?: CalloutProps["role"];
  severity: CalloutProps["severity"];
  testId?: string;
  text?: string;
  title?: string;
};

export function DismissibleCallout({
  children,
  closeLabel,
  linkText,
  onClose,
  onLinkClick,
  role = "status",
  severity,
  testId,
  text,
  title,
}: DismissibleCalloutProps) {
  const hasClose = Boolean(closeLabel && onClose);
  const linkProps = linkText && onLinkClick ? { linkText, onLinkClick } : {};

  return (
    <div data-testid={testId}>
      <Box sx={hasClose ? styles.root : styles.rootStatic}>
        {text ? (
          <Callout
            {...linkProps}
            role={role}
            severity={severity}
            text={text}
            title={title}
          />
        ) : (
          <Callout
            {...linkProps}
            role={role}
            severity={severity}
            title={title}
          >
            {children}
          </Callout>
        )}
        {hasClose ? (
          <button
            aria-label={closeLabel}
            onClick={onClose}
            onFocus={(event) => {
              Object.assign(
                event.currentTarget.style,
                styles.closeButtonFocus as CSSProperties,
              );
            }}
            onBlur={(event) => {
              event.currentTarget.style.outline = "";
              event.currentTarget.style.outlineColor = "";
              event.currentTarget.style.outlineOffset = "";
              event.currentTarget.style.outlineStyle = "";
              event.currentTarget.style.outlineWidth = "";
            }}
            style={styles.closeButton as CSSProperties}
            type="button"
          >
            <CloseIcon
              aria-hidden
              style={styles.closeIcon as CSSProperties}
            />
          </button>
        ) : null}
      </Box>
    </div>
  );
}
