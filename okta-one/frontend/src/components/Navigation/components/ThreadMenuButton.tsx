'use client';

import { FC, useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { DeleteIcon, MoreIcon } from '@okta/odyssey-react-mui/icons';
import { HueBlue50 } from '@okta/odyssey-design-tokens';
import { styles } from './ThreadMenuButton.styles';

const FOCUSABLE_SELECTOR =
  'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

const getFocusableElements = (): HTMLElement[] =>
  Array.from(document.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));

export const ThreadMenuButton: FC<{
  threadId: string;
  onDelete: (id: string) => void;
  menuPosition?: 'top' | 'bottom';
}> = ({ threadId, onDelete, menuPosition = 'bottom' }) => {
  const [isNavItemHovered, setIsNavItemHovered] = useState(false);
  const [isButtonHovered, setIsButtonHovered] = useState(false);
  const [isButtonFocused, setIsButtonFocused] = useState(false);
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const [buttonRect, setButtonRect] = useState<DOMRect | null>(null);
  // The button portals into its own nav item <li> (as a sibling of
  // Odyssey's role="button" row) rather than document.body, so it keeps
  // correct tab order instead of landing at the end of the page.
  const [portalTarget, setPortalTarget] = useState<HTMLLIElement | null>(null);
  const [menuPos, setMenuPos] = useState<{
    top?: number;
    bottom?: number;
    left: number;
  }>({ left: 0 });
  const anchorRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const deleteButtonRef = useRef<HTMLButtonElement>(null);
  const hideTimerRef = useRef<ReturnType<typeof setTimeout>>();

  const shown =
    isNavItemHovered || isButtonHovered || isButtonFocused || isMenuOpen;

  const updateButtonRect = useCallback(() => {
    const anchor = anchorRef.current;
    if (anchor) setButtonRect(anchor.getBoundingClientRect());
  }, []);

  // Mount the button as soon as the nav item exists (so keyboard/AT users
  // can always reach it), then show/hide it visually based on hover or
  // focus of the parent nav item.
  useEffect(() => {
    const anchor = anchorRef.current;
    if (!anchor) return;
    const navItem = anchor.closest('li');
    if (!navItem) return;

    setPortalTarget(navItem);
    updateButtonRect();

    const show = () => {
      clearTimeout(hideTimerRef.current);
      updateButtonRect();
      setIsNavItemHovered(true);
    };
    // Small delay so transitioning cursor from nav item → portaled button
    // doesn't flash the button away (mouseleave fires before mouseenter).
    const hide = () => {
      hideTimerRef.current = setTimeout(() => setIsNavItemHovered(false), 50);
    };

    navItem.addEventListener('mouseenter', show);
    navItem.addEventListener('mouseleave', hide);
    navItem.addEventListener('focusin', show);
    navItem.addEventListener('focusout', hide);
    return () => {
      navItem.removeEventListener('mouseenter', show);
      navItem.removeEventListener('mouseleave', hide);
      navItem.removeEventListener('focusin', show);
      navItem.removeEventListener('focusout', hide);
      clearTimeout(hideTimerRef.current);
    };
  }, [updateButtonRect]);

  // Close menu on outside click
  useEffect(() => {
    if (!isMenuOpen) return;
    const handle = (e: MouseEvent) => {
      if (
        !menuRef.current?.contains(e.target as Node) &&
        !buttonRef.current?.contains(e.target as Node)
      ) {
        setIsMenuOpen(false);
      }
    };
    document.addEventListener('mousedown', handle);
    return () => document.removeEventListener('mousedown', handle);
  }, [isMenuOpen]);

  // Move focus into the menu on open (standard menu-button behavior). On
  // close, focus goes to pendingFocusRef's target if Tab set one, otherwise
  // back to the trigger (Escape/outside-click/Delete-click). Skip the
  // initial mount — isMenuOpen starts false and this must not steal focus
  // on first render.
  const hasOpenedRef = useRef(false);
  const pendingFocusRef = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (isMenuOpen) {
      hasOpenedRef.current = true;
      deleteButtonRef.current?.focus();
    } else if (hasOpenedRef.current) {
      const pendingFocus = pendingFocusRef.current;
      pendingFocusRef.current = null;
      (pendingFocus ?? buttonRef.current)?.focus();
    }
  }, [isMenuOpen]);

  const handleMenuKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.stopPropagation();
      setIsMenuOpen(false);
      return;
    }
    // The menu portals to document.body, disconnected from the trigger's
    // position in the page, so native Tab traversal from a menu item lands
    // somewhere unrelated (or nowhere). Close the menu and drive focus
    // explicitly: Tab moves to whatever is next after the trigger in page
    // order (e.g. the next recent chat), Shift+Tab returns to the trigger.
    if (e.key === 'Tab') {
      e.preventDefault();
      e.stopPropagation();
      if (!e.shiftKey) {
        const focusable = getFocusableElements();
        const triggerIndex = buttonRef.current
          ? focusable.indexOf(buttonRef.current)
          : -1;
        pendingFocusRef.current =
          triggerIndex >= 0 ? (focusable[triggerIndex + 1] ?? null) : null;
      }
      setIsMenuOpen(false);
    }
  };

  const handleButtonClick = (e: React.MouseEvent) => {
    e.stopPropagation();
    const rect = buttonRef.current?.getBoundingClientRect() ?? buttonRect;
    if (rect) {
      setMenuPos(
        menuPosition === 'top'
          ? { bottom: window.innerHeight - rect.top + 4, left: rect.left }
          : { top: rect.bottom + 4, left: rect.left }
      );
    }
    setIsMenuOpen((prev) => !prev);
  };

  const handleDelete = (e: React.MouseEvent) => {
    e.stopPropagation();
    setIsMenuOpen(false);
    setIsNavItemHovered(false);
    setIsButtonHovered(false);
    onDelete(threadId);
  };

  return (
    // Non-interactive anchor: holds layout space and provides position for
    // the portaled button. Not a button itself, so no nesting violation.
    <span ref={anchorRef} style={styles.wrapper}>
      {portalTarget &&
        createPortal(
          <button
            ref={buttonRef}
            onClick={handleButtonClick}
            aria-label="More options"
            aria-expanded={isMenuOpen}
            onMouseEnter={() => {
              clearTimeout(hideTimerRef.current);
              updateButtonRect();
              setIsButtonHovered(true);
            }}
            onMouseLeave={() => setIsButtonHovered(false)}
            onFocus={() => {
              updateButtonRect();
              setIsButtonFocused(true);
            }}
            onBlur={() => setIsButtonFocused(false)}
            style={styles.menuButton(isMenuOpen, shown, buttonRect)}
          >
            <MoreIcon />
          </button>,
          portalTarget
        )}
      {isMenuOpen &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            ref={menuRef}
            role="menu"
            onKeyDown={handleMenuKeyDown}
            style={{
              ...styles.menu,
              top: menuPos.top,
              bottom: menuPos.bottom,
              left: menuPos.left,
            }}
          >
            <button
              ref={deleteButtonRef}
              role="menuitem"
              onClick={handleDelete}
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
              <DeleteIcon />
              Delete
            </button>
          </div>,
          document.body
        )}
    </span>
  );
};
