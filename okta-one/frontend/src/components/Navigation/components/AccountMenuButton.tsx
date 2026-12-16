'use client';

import { FC, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ChevronRightIcon } from '@okta/odyssey-react-mui/icons';
import { HueBlue50 } from '@okta/odyssey-design-tokens';
import { styles } from './ThreadMenuButton.styles';

export const AccountMenuButton: FC<{
  onLogout: () => void;
}> = ({ onLogout }) => {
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
    const row = wrapper.closest('[data-account-row]') as HTMLElement | null;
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
        '[data-account-row]'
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

  const handleLogout = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsMenuOpen(false);
    onLogout();
  };

  return (
    <span ref={wrapperRef} style={styles.wrapper}>
      <button
        aria-label="Account options"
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
              onClick={handleLogout}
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
              Log out
            </button>
          </div>,
          document.body
        )}
    </span>
  );
};
