import { useId } from "react";
import { Drawer as MuiDrawer, Box } from "@mui/material";
import {
  Button,
  Heading5,
  Paragraph,
  type DrawerProps,
} from "@okta/odyssey-react-mui";
import { CloseIcon } from "@okta/odyssey-react-mui/icons";
import type { ReactNode } from "react";
import { subtitleDrawerStyles as styles } from "./subtitle-drawer.styles";

export function SubtitleDrawer({
  subtitle,
  title,
  children,
  isOpen,
  onClose,
  ariaLabel,
  testId,
  variant,
  hasDividers,
  primaryCallToActionComponent,
  secondaryCallToActionComponent,
  tertiaryCallToActionComponent,
  width,
  titleAccessory,
}: DrawerProps & {
  subtitle: ReactNode;
  width?: string;
  /** Shown beside the title, for example a status badge. */
  titleAccessory?: ReactNode;
}) {
  const titleId = useId();
  return (
    <MuiDrawer
      anchor="right"
      open={isOpen}
      onClose={onClose}
      variant={variant}
      data-se={testId}
      PaperProps={{
        sx: width ? { width, maxWidth: "100%" } : undefined,
        role: "dialog",
        "aria-labelledby": titleId,
        "aria-modal": variant !== "persistent",
      }}
    >
      <Box sx={styles.frame}>
        <Box
          component="header"
          sx={[styles.header, ...(hasDividers ? [styles.headerDivider] : [])]}
        >
          <Box sx={styles.heading}>
            {titleAccessory ? (
              <Box sx={styles.titleRow}>
                {/* One line: a long title is cut off with an ellipsis and the badge stays beside it. */}
                <Box sx={styles.titleText}>
                  <Heading5>
                    <span id={titleId}>{title}</span>
                  </Heading5>
                </Box>
                {titleAccessory}
              </Box>
            ) : (
              <Heading5>
                <span id={titleId}>{title}</span>
              </Heading5>
            )}
            {subtitle ? (
              <Box sx={styles.subtitle}>
                <Paragraph>{subtitle}</Paragraph>
              </Box>
            ) : null}
          </Box>
          <Button
            ariaLabel={ariaLabel}
            startIcon={<CloseIcon />}
            variant="floating"
            size="small"
            onClick={(event) => onClose(event, "closeButtonClick")}
          />
        </Box>
        <Box
          sx={styles.body}
          tabIndex={0}
        >
          {children}
        </Box>
        {primaryCallToActionComponent ||
        secondaryCallToActionComponent ||
        tertiaryCallToActionComponent ? (
          <Box
            component="footer"
            sx={[styles.footer, ...(hasDividers ? [styles.footerDivider] : [])]}
          >
            {tertiaryCallToActionComponent}
            {secondaryCallToActionComponent}
            {primaryCallToActionComponent}
          </Box>
        ) : null}
      </Box>
    </MuiDrawer>
  );
}
