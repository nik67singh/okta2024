'use client';

import { FC } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import {
  CollapseRightIcon,
  // SearchIcon, // used only by the commented-out Search chats button
  UserIcon,
  WorkflowsIcon,
} from '@okta/odyssey-react-mui/icons';
import { NewChatIcon } from '@/assets/NewChatIcon';
import { TicketIcon } from '@/assets/TicketIcon';
import { SlackIcon } from '@/assets/SlackIcon';
import { FeedbackIcon } from '@/components/Navigation/components/FeedbackIcon';
import { Tooltip } from '@/components/Tooltip';
import {
  styles,
  itemStyle,
  expandItemStyle,
  itemHoverCSS,
} from './CollapsedSidebar.styles';

export namespace CollapsedSidebar {
  export interface Props {
    newChatHandler: () => void;
    searchHandler: () => void;
    connectToolsHandler: () => void;
    myTicketsHandler: () => void;
    tryDexOnSlackHandler: () => void;
    feedbackHandler: () => void;
    logoutHandler: () => void;
    onExpand: () => void;
  }
}

export const CollapsedSidebar: FC<CollapsedSidebar.Props> = ({
  newChatHandler,
  // searchHandler,
  connectToolsHandler,
  myTicketsHandler,
  tryDexOnSlackHandler,
  feedbackHandler,
  logoutHandler,
  onExpand,
}) => (
  <Box sx={styles.root}>
    <style>{itemHoverCSS}</style>
    <Tooltip label="Expand sidebar" position="right">
      <button
        className="collapsed-sidebar-item collapsed-sidebar-expand"
        style={expandItemStyle}
        onClick={onExpand}
        aria-label="Expand sidebar"
      >
        <CollapseRightIcon />
      </button>
    </Tooltip>
    <Tooltip label="New Chat" position="right">
      <button
        className="collapsed-sidebar-item collapsed-sidebar-new-chat"
        style={itemStyle}
        onClick={newChatHandler}
        aria-label="New Chat"
      >
        <NewChatIcon />
      </button>
    </Tooltip>
    {/* Search chats is disabled; restore with SearchIcon and searchHandler.
    <Tooltip label="Search chats" position="right">
      <button
        className="collapsed-sidebar-item"
        style={itemStyle}
        onClick={searchHandler}
        aria-label="Search chats"
      >
        <SearchIcon />
      </button>
    </Tooltip>
    */}
    <Tooltip label="Connect Tools" position="right">
      <button
        className="collapsed-sidebar-item"
        style={itemStyle}
        onClick={connectToolsHandler}
        aria-label="Connect Tools"
      >
        <WorkflowsIcon />
      </button>
    </Tooltip>
    <Tooltip label="My Tickets" position="right">
      <button
        className="collapsed-sidebar-item"
        style={itemStyle}
        onClick={myTicketsHandler}
        aria-label="My Tickets"
      >
        <TicketIcon />
      </button>
    </Tooltip>
    <Box sx={styles.bottomSection}>
      <Tooltip label="Try Dex on Slack" position="right">
        <button
          className="collapsed-sidebar-item"
          style={itemStyle}
          onClick={tryDexOnSlackHandler}
          aria-label="Try Dex on Slack"
        >
          <SlackIcon />
        </button>
      </Tooltip>
      <Tooltip label="Feedback" position="right">
        <button
          className="collapsed-sidebar-item"
          style={itemStyle}
          onClick={feedbackHandler}
          aria-label="Feedback"
        >
          <FeedbackIcon />
        </button>
      </Tooltip>
      <Tooltip label="Log Out" position="right">
        <button
          className="collapsed-sidebar-item"
          style={itemStyle}
          onClick={logoutHandler}
          aria-label="Log Out"
        >
          <UserIcon />
        </button>
      </Tooltip>
    </Box>
  </Box>
);
