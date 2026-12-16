'use client';

import { FC, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  ChevronRightIcon,
  ExternalLinkIcon,
} from '@okta/odyssey-react-mui/icons';
import { HueBlue50 } from '@okta/odyssey-design-tokens';
import { styles } from './ThreadMenuButton.styles';

const REPORT_INCIDENT_URL =
  'https://okta.service-now.com/lighthouse?id=sc_cat_item&sys_id=534f4a19dbfe0110de5bef92ca961996';
const FEEDBACK_IDEAS_URL =
  'https://oktainc.atlassian.net/servicedesk/customer/portal/3438/group/3543/create/4101';

export const ContactMenuButton: FC = () => {
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [menuPos, setMenuPos] = useState<{
    top?: number;
    bottom?: number;
    left: number;
  }>({ left: 0 });
  const wrapperRef = useRef<HTMLSpanElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Open menu when clicking anywhere on the row (button's stopPropagation
  // prevents double-firing when the chevron itself is clicked directly)
  useEffect(() => {
    const wrapper = wrapperRef.current;
    if (!wrapper) return;
    const row = wrapper.closest('[data-contact-row]') as HTMLElement | null;
    if (!row) return;

    const handleRowClick = () => {
      const rect = row.getBoundingClientRect();
      setMenuPos({
        bottom: window.innerHeight - rect.bottom,
        left: rect.right + 4,
      });
      setIsMenuOpen((prev) => !prev);
    };

    row.addEventListener('click', handleRowClick);
    return () => row.removeEventListener('click', handleRowClick);
  }, []);

  useEffect(() => {
    if (!isMenuOpen) return;
    const handle = (e: MouseEvent) => {
      const row = wrapperRef.current?.closest(
        '[data-contact-row]'
      ) as HTMLElement | null;
      if (
        !menuRef.current?.contains(e.target as Node) &&
        !row?.contains(e.target as Node)
      ) {
        setIsMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handle);
    return () => document.removeEventListener('mousedown', handle);
  }, [isMenuOpen]);

  const handleLink = (e: React.MouseEvent, url: string) => {
    e.stopPropagation();
    setIsMenuOpen(false);
    window.open(url, '_blank', 'noopener,noreferrer');
  };

  return (
    <span ref={wrapperRef} style={styles.wrapper}>
      <button
        aria-label="Contact options"
        aria-expanded={isMenuOpen}
        style={styles.menuButton(isMenuOpen, true)}
      >
        <ChevronRightIcon />
      </button>
      {isMenuOpen &&
        createPortal(
          <div
            ref={menuRef}
            role="menu"
            style={{
              ...styles.menu,
              top: menuPos.top,
              bottom: menuPos.bottom,
              left: menuPos.left,
            }}
          >
            <button
              role="menuitem"
              onClick={(e) => handleLink(e, REPORT_INCIDENT_URL)}
              style={styles.deleteButton}
              onMouseEnter={(e) => {
                (e.currentTarget as HTMLButtonElement).style.backgroundColor =
                  HueBlue50;
              }}
              onMouseLeave={(e) => {
                (e.currentTarget as HTMLButtonElement).style.backgroundColor =
                  'transparent';
              }}
            >
              <ExternalLinkIcon />
              Report an Issue
            </button>
            <button
              role="menuitem"
              onClick={(e) => handleLink(e, FEEDBACK_IDEAS_URL)}
              style={styles.deleteButton}
              onMouseEnter={(e) => {
                (e.currentTarget as HTMLButtonElement).style.backgroundColor =
                  HueBlue50;
              }}
              onMouseLeave={(e) => {
                (e.currentTarget as HTMLButtonElement).style.backgroundColor =
                  'transparent';
              }}
            >
              <ExternalLinkIcon />
              Feedback & Ideas
            </button>
          </div>,
          document.body
        )}
    </span>
  );
};
