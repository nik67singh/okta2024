"use client";

import { FC, useCallback, useId, useRef } from "react";
import { Box, Link, Support } from "@okta/odyssey-react-mui";
import { LinkIcon } from "@okta/odyssey-react-mui/icons";
import { toSafeNavigationUrl } from "../../lib/safeNavigationUrl";
import {
  arrowStyle,
  popoverContentStyles,
  popoverStyle,
  styles,
  triggerStyle,
} from "./Sources.styles";
import type { Source } from "../../types";

export namespace Sources {
  export interface Props {
    sources: Source[];
    display?: "popover" | "inline";
  }
}

export const getDisplaySources = (sources: Source[]) =>
  sources.map((source) => ({
    ...source,
    label: source.title || source.uri,
    safeUrl: toSafeNavigationUrl(source.uri),
  }));

export const Sources: FC<Sources.Props> = ({
  sources,
  display = "popover",
}) => {
  const popoverId = useId();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popoverRef = useRef<HTMLDivElement>(null);
  const closeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const updatePosition = useCallback(() => {
    if (!triggerRef.current || !popoverRef.current) return;
    const rect = triggerRef.current.getBoundingClientRect();
    popoverRef.current.style.left = `${rect.left + rect.width / 2}px`;
    popoverRef.current.style.top = `${rect.top}px`;
  }, []);

  const openPopover = useCallback(() => {
    if (closeTimerRef.current) {
      clearTimeout(closeTimerRef.current);
      closeTimerRef.current = null;
    }
    updatePosition();
    popoverRef.current?.showPopover();
  }, [updatePosition]);

  const closePopover = useCallback(() => {
    closeTimerRef.current = setTimeout(() => {
      // Keep the popover open while focus moved into it (e.g. tabbing to a
      // source link) rather than away from the trigger entirely.
      if (
        popoverRef.current?.contains(document.activeElement) ||
        document.activeElement === triggerRef.current
      ) {
        return;
      }
      popoverRef.current?.hidePopover();
    }, 150);
  }, []);

  // Keep source attribution visible even when an upstream connector returns
  // an internal URI (for example, an s3:// identifier). Only safe web URLs
  // become links; unsupported protocols remain plain text.
  const displaySources = getDisplaySources(sources);

  if (!displaySources.length) return null;

  const count = displaySources.length;
  const label = count === 1 ? "1 source" : `${count} sources`;

  if (display === "inline") {
    return (
      <Box sx={styles.inlineRoot}>
        <Support component="span">Sources: </Support>
        {displaySources.map((source, index) => (
          <span key={`${source.uri}-${index}`}>
            {index > 0 && " · "}
            {source.safeUrl ? (
              <Link
                href={source.safeUrl}
                target="_blank"
                rel="noopener noreferrer"
              >
                {source.label}
              </Link>
            ) : (
              source.label
            )}
          </span>
        ))}
      </Box>
    );
  }

  return (
    <Box sx={styles.root}>
      <LinkIcon />
      <Support component="span">
        Referenced from{" "}
        <button
          ref={triggerRef}
          type="button"
          style={triggerStyle}
          aria-controls={popoverId}
          onMouseEnter={openPopover}
          onMouseLeave={closePopover}
          onFocus={openPopover}
          onBlur={closePopover}
        >
          {label}
        </button>
      </Support>
      <div
        ref={popoverRef}
        id={popoverId}
        popover="manual"
        style={popoverStyle}
        onMouseEnter={openPopover}
        onMouseLeave={closePopover}
        onFocus={openPopover}
        onBlur={closePopover}
      >
        <Box sx={popoverContentStyles}>
          {displaySources.map((source, index) => {
            const key = `${source.uri}-${index}`;
            return source.safeUrl ? (
              <Link
                key={key}
                href={source.safeUrl}
                target="_blank"
                rel="noopener noreferrer"
                variant="monochrome"
              >
                {source.label}
              </Link>
            ) : (
              <Support component="span" key={key}>
                {source.label}
              </Support>
            );
          })}
        </Box>
        <div style={arrowStyle} />
      </div>
    </Box>
  );
};
