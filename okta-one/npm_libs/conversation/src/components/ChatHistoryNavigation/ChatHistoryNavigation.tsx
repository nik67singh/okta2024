"use client";

import type { FC, ReactNode } from "react";
import {
  Box as MuiBox,
  Drawer as MuiDrawer,
  Skeleton as MuiSkeleton,
} from "@mui/material";
import { Box, Button } from "@okta/odyssey-react-mui";
import { AddIcon, ChatIcon, CloseIcon } from "@okta/odyssey-react-mui/icons";
import { chatHistoryNavigationStyles as styles } from "./ChatHistoryNavigation.styles";

export interface ChatHistoryNavigationEntry {
  id: string;
  title: string;
  subtitle: string;
}

export namespace ChatHistoryNavigation {
  export interface Props {
    brand: ReactNode;
    entries: ChatHistoryNavigationEntry[];
    selectedId?: string | null;
    footer: ReactNode;
    newChatLabel: string;
    historyLabel: string;
    emptyLabel: string;
    loadingLabel: string;
    closeLabel?: string;
    error?: string | null;
    isLoading?: boolean;
    isBusy?: boolean;
    isNewChatDisabled?: boolean;
    isMobileOpen?: boolean;
    onMobileClose?: () => void;
    onNewChat: () => void;
    onSelect: (entry: ChatHistoryNavigationEntry) => void;
  }
}

const NavigationPanel: FC<ChatHistoryNavigation.Props> = ({
  brand,
  entries,
  selectedId,
  footer,
  newChatLabel,
  historyLabel,
  emptyLabel,
  loadingLabel,
  error,
  isLoading,
  isBusy,
  isNewChatDisabled,
  onNewChat,
  onSelect,
}) => (
  <Box sx={styles.panel}>
    <Box sx={styles.brand}>{brand}</Box>
    <Box sx={styles.actions}>
      <MuiBox
        component="button"
        disabled={isNewChatDisabled || isBusy}
        onClick={onNewChat}
        sx={styles.newChatButton}
        type="button"
      >
        <AddIcon aria-hidden="true" />
        <span>{newChatLabel}</span>
      </MuiBox>
    </Box>
    <MuiBox component="nav" aria-label={historyLabel} sx={styles.history}>
      <Box component="h2" sx={styles.historyHeading}>
        {historyLabel}
      </Box>
      {error ? (
        <MuiBox
          component="p"
          role="alert"
          sx={[styles.message, styles.errorMessage]}
        >
          {error}
        </MuiBox>
      ) : isLoading ? (
        <MuiBox
          aria-label={loadingLabel}
          data-testid="chat-history-loading"
          role="status"
          sx={styles.loadingList}
        >
          {Array.from({ length: 6 }, (_, item) => (
            <MuiSkeleton
              animation="wave"
              aria-hidden="true"
              key={item}
              sx={styles.loadingItem}
              variant="rectangular"
            />
          ))}
        </MuiBox>
      ) : entries.length === 0 ? (
        <MuiBox component="p" sx={styles.message}>
          {emptyLabel}
        </MuiBox>
      ) : (
        <Box component="ul" sx={styles.historyList}>
          {entries.map((entry) => (
            <li key={entry.id}>
              <MuiBox
                aria-current={selectedId === entry.id ? "page" : undefined}
                component="button"
                disabled={isBusy}
                onClick={() => onSelect(entry)}
                sx={styles.historyButton}
                type="button"
              >
                <Box component="span" sx={styles.historyIcon}>
                  <ChatIcon aria-hidden="true" />
                </Box>
                <Box component="span" sx={styles.historyText}>
                  <Box component="span" sx={styles.historyTitle}>
                    {entry.title}
                  </Box>
                  <Box component="span" sx={styles.historySubtitle}>
                    {entry.subtitle}
                  </Box>
                </Box>
              </MuiBox>
            </li>
          ))}
        </Box>
      )}
    </MuiBox>
    <Box component="footer" sx={styles.footer}>
      {footer}
    </Box>
  </Box>
);

export const ChatHistoryNavigation: FC<ChatHistoryNavigation.Props> = (
  props,
) => (
  <>
    <MuiBox
      component="aside"
      aria-label={props.historyLabel}
      sx={styles.desktop}
    >
      <NavigationPanel {...props} />
    </MuiBox>
    <MuiDrawer
      anchor="left"
      onClose={() => props.onMobileClose?.()}
      open={props.isMobileOpen ?? false}
      PaperProps={{
        "aria-label": props.historyLabel,
        sx: styles.mobileDrawer,
      }}
    >
      <Box sx={styles.mobileHeader}>
        <Box component="h2" sx={styles.mobileTitle}>
          {props.historyLabel}
        </Box>
        <Button
          ariaLabel={props.closeLabel ?? `Close ${props.historyLabel}`}
          label=""
          onClick={() => props.onMobileClose?.()}
          size="small"
          startIcon={<CloseIcon />}
          variant="floating"
        />
      </Box>
      <Box sx={styles.mobilePanel}>
        <NavigationPanel
          {...props}
          onNewChat={() => {
            props.onNewChat();
            props.onMobileClose?.();
          }}
          onSelect={(entry) => {
            props.onSelect(entry);
            props.onMobileClose?.();
          }}
        />
      </Box>
    </MuiDrawer>
  </>
);
