'use client';

import { FC, useEffect, useRef, ReactNode, useState } from 'react';
import { SideNav as OdysseySideNav } from '@okta/odyssey-react-mui/labs';
import {
  ChatIcon,
  // SearchIcon, // used only by the commented-out Search chats item
  ExternalLinkIcon,
  UserIcon,
  WorkflowsIcon,
} from '@okta/odyssey-react-mui/icons';
import { TicketIcon } from '@/assets/TicketIcon';
import { Badge } from '@/components/Badge';
import { NewChatIcon } from '@/assets/NewChatIcon';
import { SlackIcon } from '@/assets/SlackIcon';
import { Box } from '@okta/odyssey-react-mui';
import {
  styles,
  getConnectToolsCountVar,
  getPendingTitleStyles,
  getFooterNavItemStyle,
  getAccountNavItemStyle,
  externalLinkIconStyle,
  accountNavItemNameStyle,
  accountNavItemNameLineStyle,
  accountNavItemEmailLineStyle,
} from './Navigation.styles';

const IconSlot: FC<{ children: ReactNode }> = ({ children }) => (
  <Box sx={styles.iconSlot}>{children}</Box>
);
import Image from 'next/image';
import { usePathname } from 'next/navigation';
import { ThreadMenuButton } from './components/ThreadMenuButton';
import { AccountMenuButton } from './components/AccountMenuButton';
import { ContactMenuButton } from './components/ContactMenuButton';
import { RecentItemTooltip } from './components/RecentItemTooltip';
import { FeedbackIcon } from './components/FeedbackIcon';
import { CollapsedSidebar } from '@/components/CollapsedSidebar';

export namespace Navigation {
  export interface Props {
    recents: RecentChat[];
    user: MeResponse['user'];
    logoutHandler: () => void;
    newChatHandler: () => void;
    searchHandler: () => void;
    connectToolsHandler: () => void;
    myTicketsHandler: () => void;
    tryDexOnSlackHandler: () => void;
    connectedAppsCount: number;
    totalAppsCount: number;
    recentChatHandler: (id: string) => void;
    deleteHandler: (id: string) => void;
    isLoading: boolean;
    selectedId?: string;
    onLoadMore?: () => void;
    isLoadingMore?: boolean;
    hasMore?: boolean;
    isCollapsible?: boolean;
    onCollapse?: () => void;
  }
}

const PENDING_TITLE_LABEL = 'Loading title\u2026';
const FEEDBACK_URL =
  'https://oktainc.atlassian.net/servicedesk/customer/portal/3438/group/3543/create/4101';

const RecentEndIcon: FC<{
  isPending: boolean;
  label: string;
  threadId: string;
  onDelete: (id: string) => void;
}> = ({ isPending, label, threadId, onDelete }) => (
  <>
    {!isPending && <RecentItemTooltip label={label} />}
    <ThreadMenuButton threadId={threadId} onDelete={onDelete} />
  </>
);

export const Navigation: FC<Navigation.Props> = ({
  user,
  recents,
  logoutHandler,
  newChatHandler,
  searchHandler,
  connectToolsHandler,
  myTicketsHandler,
  tryDexOnSlackHandler,
  connectedAppsCount,
  totalAppsCount,
  recentChatHandler,
  deleteHandler,
  isLoading,
  selectedId,
  onLoadMore,
  isLoadingMore,
  hasMore,
  isCollapsible,
  onCollapse,
}) => {
  const pathname = usePathname();
  const isTickets = pathname?.includes('tickets') ?? false;

  const name = user?.name || 'Oktanaut';
  const email = user?.email;
  const containerRef = useRef<HTMLDivElement>(null);
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [isContactHovered, setIsContactHovered] = useState(false);
  const [isAccountHovered, setIsAccountHovered] = useState(false);
  const [isDexOnSlackHovered, setIsDexOnSlackHovered] = useState(false);

  useEffect(() => {
    if (!isCollapsible) return;
    const container = containerRef.current;
    if (!container) return;

    const handler = (e: MouseEvent) => {
      if ((e.target as HTMLElement).closest('[data-sidenav-toggle]')) {
        setIsCollapsed(true);
        onCollapse?.();
      }
    };

    container.addEventListener('click', handler);
    return () => container.removeEventListener('click', handler);
  }, [isCollapsible, onCollapse, isCollapsed]);

  // Threads whose title is still being generated. Driven off persisted
  // status (from the backend), so the shimmer is consistent across reloads,
  // tabs, and devices — not tied to ephemeral client state.
  const pendingIds = recents
    .filter((r) => r.status === 'pending')
    .map((r) => r.id);

  useEffect(() => {
    if (!hasMore || !onLoadMore) return;
    const container = containerRef.current;
    if (!container) return;

    // Find the first scrollable descendant (OdysseySideNav's internal list)
    const allChildren = Array.from(
      container.querySelectorAll('*')
    ) as HTMLElement[];
    const scrollable =
      allChildren.find((el) => {
        const { overflowY, overflow } = window.getComputedStyle(el);
        return (
          overflowY === 'auto' ||
          overflowY === 'scroll' ||
          overflow === 'auto' ||
          overflow === 'scroll'
        );
      }) ?? container;

    const handleScroll = () => {
      if (isLoadingMore) return;
      const { scrollTop, scrollHeight, clientHeight } = scrollable;
      if (scrollHeight - scrollTop - clientHeight < 150) {
        onLoadMore();
      }
    };

    scrollable.addEventListener('scroll', handleScroll, { passive: true });
    return () => scrollable.removeEventListener('scroll', handleScroll);
  }, [hasMore, onLoadMore, recents, isLoadingMore]);

  if (isCollapsed) {
    return (
      <CollapsedSidebar
        newChatHandler={newChatHandler}
        searchHandler={searchHandler}
        connectToolsHandler={connectToolsHandler}
        myTicketsHandler={myTicketsHandler}
        tryDexOnSlackHandler={tryDexOnSlackHandler}
        feedbackHandler={() =>
          window.open(FEEDBACK_URL, '_blank', 'noopener,noreferrer')
        }
        logoutHandler={logoutHandler}
        onExpand={() => setIsCollapsed(false)}
      />
    );
  }

  return (
    <Box
      ref={containerRef}
      sx={[
        styles.root,
        getConnectToolsCountVar(connectedAppsCount, totalAppsCount),
      ]}
    >
      {pendingIds.length > 0 && (
        <style>{pendingIds.map(getPendingTitleStyles).join('\n')}</style>
      )}
      <OdysseySideNav
        isLoading={isLoading}
        hasCustomFooter={true}
        footerComponent={
          <Box component="footer" sx={styles.footer}>
            <div
              role="button"
              tabIndex={0}
              style={getFooterNavItemStyle(isDexOnSlackHovered)}
              onClick={tryDexOnSlackHandler}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') tryDexOnSlackHandler();
              }}
              onMouseEnter={() => setIsDexOnSlackHovered(true)}
              onMouseLeave={() => setIsDexOnSlackHovered(false)}
            >
              <IconSlot>
                <SlackIcon />
              </IconSlot>
              <span style={accountNavItemNameStyle}>Try Dex on Slack</span>
              <ExternalLinkIcon sx={externalLinkIconStyle} />
            </div>
            <div
              style={getFooterNavItemStyle(isContactHovered)}
              data-contact-row="true"
              onMouseEnter={() => setIsContactHovered(true)}
              onMouseLeave={() => setIsContactHovered(false)}
            >
              <IconSlot>
                <FeedbackIcon />
              </IconSlot>
              <span style={accountNavItemNameStyle}>Contact Us</span>
              <ContactMenuButton />
            </div>
            <div
              style={getAccountNavItemStyle(isAccountHovered)}
              data-account-row="true"
              onMouseEnter={() => setIsAccountHovered(true)}
              onMouseLeave={() => setIsAccountHovered(false)}
            >
              <IconSlot>
                <UserIcon />
              </IconSlot>
              <span style={accountNavItemNameStyle}>
                <span style={accountNavItemNameLineStyle}>{name}</span>
                {email && (
                  <span style={accountNavItemEmailLineStyle}>{email}</span>
                )}
              </span>
              <AccountMenuButton onLogout={logoutHandler} />
            </div>
          </Box>
        }
        isCollapsible={isCollapsible}
        logoProps={{
          ariaLabel: 'Okta One logo',
          href: '/',
          logoComponent: (
            <Image
              alt="Okta One"
              src="/navigation-logo.svg"
              width={213}
              height={41}
            />
          ),
        }}
        sideNavItems={[
          {
            startIcon: (
              <IconSlot>
                <NewChatIcon />
              </IconSlot>
            ),
            id: 'new-chat',
            label: 'New Chat',
            onClick: newChatHandler,
          },
          // Search chats is disabled; restore with SearchIcon.
          // {
          //   startIcon: (
          //     <IconSlot>
          //       <SearchIcon />
          //     </IconSlot>
          //   ),
          //   id: 'search',
          //   label: 'Search chats',
          //   onClick: searchHandler,
          // },
          {
            startIcon: (
              <IconSlot>
                <WorkflowsIcon />
              </IconSlot>
            ),
            id: 'connect-tools',
            label: 'Connect Tools',
            endIcon: <Badge text="New" />,
            onClick: connectToolsHandler,
          },
          {
            startIcon: (
              <IconSlot>
                <TicketIcon />
              </IconSlot>
            ),
            id: 'my-tickets',
            label: 'My Tickets',
            isSelected: isTickets,
            onClick: myTicketsHandler,
          },
          {
            id: 'recents',
            isSectionHeader: true,
            label: 'Recents',
          },
          ...recents.map(({ id, label, status }) => {
            const isPending = status === 'pending';
            return {
              id,
              label: isPending ? PENDING_TITLE_LABEL : label,
              startIcon: (
                <IconSlot>
                  <ChatIcon />
                </IconSlot>
              ),
              isSelected: id === selectedId,
              onClick: () => recentChatHandler(id),
              endIcon: (
                <RecentEndIcon
                  isPending={isPending}
                  label={label}
                  threadId={id}
                  onDelete={deleteHandler}
                />
              ),
            };
          }),
          ...(isLoadingMore
            ? [{ id: 'loading-more', label: 'Loading…', isDisabled: true }]
            : []),
        ]}
      />
    </Box>
  );
};
