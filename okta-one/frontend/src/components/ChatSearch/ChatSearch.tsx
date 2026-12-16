'use client';

import { FC, KeyboardEvent, useEffect, useRef, useState } from 'react';
// Odyssey Box has no onClick; ButtonBase gives an accessible button with sx.
import { ButtonBase, InputBase } from '@mui/material';
import {
  Box,
  Button,
  CircularProgress,
  Support,
} from '@okta/odyssey-react-mui';
import { ChatIcon, CloseIcon, SearchIcon } from '@okta/odyssey-react-mui/icons';
import { Modal } from '@/components/Modal';
import { searchThreads, type ThreadSearchResponse } from '@/lib/searchThreads';
import { formatRelativeTime } from './formatRelativeTime';
import { styles } from './ChatSearch.styles';

const DEBOUNCE_MS = 500;
const PAGE_SIZE = 10;
const MAX_RECENTS = 5;
const LIST_LABEL_ID = 'chat-search-list-label';

export namespace ChatSearch {
  export interface Props {
    isOpen: boolean;
    onClose: () => void;
    recents: RecentChat[];
    onSelect: (threadId: string) => void;
  }
}

const EmptySearchIllustration: FC = () => (
  <svg width="72" height="72" viewBox="0 0 72 72" fill="none" aria-hidden>
    <circle cx="36" cy="36" r="36" fill="#EEF0FD" />
    <circle
      cx="33"
      cy="32"
      r="13"
      fill="#D5DAFA"
      stroke="#A3ADF0"
      strokeWidth="4"
    />
    <path
      d="M43 42l11 11"
      stroke="#A3ADF0"
      strokeWidth="5"
      strokeLinecap="round"
    />
  </svg>
);

interface Row {
  id: string;
  title: string;
  updatedAt?: string;
}

const ChatSearchContent: FC<Omit<ChatSearch.Props, 'isOpen'>> = ({
  onClose,
  recents,
  onSelect,
}) => {
  const [query, setQuery] = useState('');
  const [debounced, setDebounced] = useState('');
  const [response, setResponse] = useState<{
    q: string;
    data: ThreadSearchResponse | null;
  } | null>(null);

  const trimmed = debounced.trim();
  const inputRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  const getRows = () =>
    Array.from(listRef.current?.querySelectorAll<HTMLElement>('button') ?? []);

  const handleInputKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      const [first] = getRows();
      if (first) {
        e.preventDefault();
        first.focus();
      }
    }
  };

  const handleRowKeyDown = (e: KeyboardEvent) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    e.preventDefault();
    const rowEls = getRows();
    const index = rowEls.indexOf(document.activeElement as HTMLElement);
    if (e.key === 'ArrowDown') {
      rowEls[Math.min(index + 1, rowEls.length - 1)]?.focus();
    } else if (index <= 0) {
      inputRef.current?.focus();
    } else {
      rowEls[index - 1]?.focus();
    }
  };

  useEffect(() => {
    const timer = setTimeout(() => setDebounced(query), DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    if (!trimmed) return;
    let isCurrent = true;
    searchThreads(trimmed, PAGE_SIZE, 0)
      .then((data) => isCurrent && setResponse({ q: trimmed, data }))
      .catch((err) => {
        console.error('[chat-search] failed', err);
        if (isCurrent) setResponse({ q: trimmed, data: null });
      });
    return () => {
      isCurrent = false;
    };
  }, [trimmed]);

  const isSearching = query.trim() !== '';
  const isLoading = isSearching && response?.q !== query.trim();
  const data = response?.q === query.trim() ? response.data : null;
  const hasError = isSearching && !isLoading && !data;

  const rows: Row[] = isSearching
    ? (data?.results ?? []).map((r) => ({
        id: r.thread_id,
        title: r.title,
        updatedAt: r.updated_at,
      }))
    : recents.slice(0, MAX_RECENTS).map((r) => ({
        id: r.id,
        title: r.label,
        updatedAt: r.createdAt,
      }));

  const label = isSearching ? `Search results (${data?.total ?? 0})` : 'Recent';

  let announcement = '';
  if (isLoading) announcement = 'Searching';
  else if (hasError) announcement = 'Something went wrong. Please try again.';
  else if (isSearching) {
    const total = data?.total ?? 0;
    announcement =
      total === 0
        ? 'No relevant history found'
        : `${total} ${total === 1 ? 'result' : 'results'} found`;
  }

  return (
    <>
      <Box role="status" aria-live="polite" sx={styles.visuallyHidden}>
        {announcement}
      </Box>
      <Box sx={styles.header}>
        <SearchIcon />
        <InputBase
          sx={styles.input}
          placeholder="Search recent chats"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          inputRef={inputRef}
          onKeyDown={handleInputKeyDown}
          inputProps={{ 'aria-label': 'Search recent chats' }}
          autoFocus
          fullWidth
        />
        <Button
          variant="floating"
          startIcon={<CloseIcon />}
          ariaLabel="Close search"
          onClick={onClose}
        />
      </Box>
      <Box sx={styles.body}>
        {isLoading ? (
          <Box sx={styles.status}>
            <CircularProgress ariaLabel="Searching" />
          </Box>
        ) : hasError ? (
          <Box sx={styles.status}>
            <Support>Something went wrong. Please try again.</Support>
          </Box>
        ) : rows.length === 0 ? (
          <>
            {isSearching && <Box sx={styles.sectionLabel}>{label}</Box>}
            <Box sx={styles.emptyState}>
              <EmptySearchIllustration />
              <Support>
                {isSearching
                  ? 'No relevant history found. Try something else.'
                  : 'No chat history yet.'}
              </Support>
            </Box>
          </>
        ) : (
          <>
            <Box sx={styles.sectionLabel}>
              <span id={LIST_LABEL_ID}>{label}</span>
              <span aria-hidden>Last activity</span>
            </Box>
            <Box
              component="ul"
              ref={listRef}
              aria-labelledby={LIST_LABEL_ID}
              sx={styles.list}
            >
              {rows.map(({ id, title, updatedAt }) => (
                <li key={id}>
                  <ButtonBase
                    sx={styles.row}
                    onClick={() => onSelect(id)}
                    onKeyDown={handleRowKeyDown}
                  >
                    <ChatIcon />
                    <Box sx={styles.ellipsis}>{title}</Box>
                    {updatedAt && (
                      <Box component="span" sx={styles.updatedAt}>
                        {formatRelativeTime(updatedAt)}
                      </Box>
                    )}
                  </ButtonBase>
                </li>
              ))}
            </Box>
          </>
        )}
      </Box>
    </>
  );
};

export const ChatSearch: FC<ChatSearch.Props> = ({ isOpen, ...rest }) => {
  // Center in the content area beside the sidebar, which is collapsible and
  // content-sized, so measure it rather than hardcode a width. isOpen is never
  // true during SSR, so reading the DOM here can't cause a hydration mismatch.
  const offsetLeft = isOpen
    ? (document.querySelector('main')?.getBoundingClientRect().left ?? 0)
    : 0;

  return (
    <Modal
      variant="search"
      isOpen={isOpen}
      onClose={rest.onClose}
      offsetLeft={offsetLeft}
      ariaLabel="Search chats"
    >
      <ChatSearchContent {...rest} />
    </Modal>
  );
};
