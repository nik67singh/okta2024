"use client";

import {
  FC,
  ReactNode,
  useCallback,
  useEffect,
  useLayoutEffect,
  useId,
  useRef,
  useState,
} from "react";
import { flushSync } from "react-dom";
import { Box as MuiBox } from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import { Box } from "@okta/odyssey-react-mui";
import {
  CheckIcon,
  CloseIcon,
  CopyIcon,
  ThumbsDownIcon,
  ThumbsUpIcon,
} from "@okta/odyssey-react-mui/icons";
import {
  styles,
  buttonStyles,
  thumbAnimationCss,
} from "./FeedbackWidget.styles";
import { Tooltip } from "../Tooltip";
import type { MessageFeedback } from "../../types";

const DEFAULT_NEGATIVE_REASONS = [
  "Personalization issue",
  "Not factually correct",
  "Safety concern",
  "Missing content",
  "Slow or buggy",
];

type FeedbackState = "idle" | "popover_open" | "submitted";

export interface FeedbackAgentOption {
  id: string;
  name: string;
}

export namespace FeedbackWidget {
  export interface Props {
    initialFeedback?: MessageFeedback | null;
    onSubmit: (payload: {
      helpful: boolean;
      reasons?: string[];
      text?: string;
      correctAgentId?: string;
    }) => Promise<void>;
    copyContent?: string;
    /** Options shown in the "What felt off?" panel after thumbs-down.
     * Defaults to okta-one's own reason set — pass a different list to use
     * app-specific reasons (e.g. Studio's expert-agent feedback taxonomy). */
    negativeReasons?: string[];
    /** Which of `negativeReasons` reveals the "which agent should have
     * handled this?" picker below the reasons list, once `agentOptions` is
     * also supplied. Omit to skip the picker entirely (e.g. okta-one's own
     * single-agent chat has no concept of a "correct" agent). */
    misroutedReason?: string;
    /** Expert agents to choose from when `misroutedReason` is selected. */
    agentOptions?: FeedbackAgentOption[];
    /** Agent that handled this response, shown read-only for misroutes. */
    actualAgent?: FeedbackAgentOption;
    /** Label for the agent picker field. */
    agentPickerLabel?: string;
    /** Disclaimer text shown below the reasons list, above the comment box
     * (e.g. a data-handling notice). Omitted entirely when not supplied —
     * okta-one's own chat has no such notice today. */
    disclaimer?: ReactNode;
  }
}

const POPOVER_VIEWPORT_GAP = 8;
const THUMB_STYLE_ID = "fb-thumb-animations";
const DEFAULT_AGENT_PICKER_LABEL = "Which agent should have handled this?";

export const canReportMisroute = (
  misroutedReason: string | undefined,
  actualAgent: FeedbackAgentOption | undefined,
  agentOptions: FeedbackAgentOption[] | undefined,
): boolean =>
  Boolean(
    misroutedReason &&
    agentOptions?.some(
      (option) => actualAgent === undefined || option.id !== actualAgent.id,
    ),
  );

export const isMisrouteReasonDisabled = (
  _reason: string,
  _misroutedReason: string | undefined,
  _actualAgent: FeedbackAgentOption | undefined,
): boolean => false;

export const isMisrouteFeedbackDisabled = (
  _misroutedReason: string | undefined,
  _actualAgent: FeedbackAgentOption | undefined,
): boolean => false;

export const FeedbackWidget: FC<FeedbackWidget.Props> = ({
  initialFeedback,
  onSubmit,
  copyContent,
  negativeReasons = DEFAULT_NEGATIVE_REASONS,
  misroutedReason,
  agentOptions,
  actualAgent,
  agentPickerLabel = DEFAULT_AGENT_PICKER_LABEL,
  disclaimer,
}) => {
  const popoverId = useId();
  const popoverTitleId = useId();
  const agentPickerLabelId = useId();
  const agentPickerValueId = useId();
  const agentOptionsId = useId();
  // Inject thumb animation CSS once into document.head — shared across all
  // FeedbackWidget instances so the same keyframes aren't duplicated per message.
  useLayoutEffect(() => {
    if (document.getElementById(THUMB_STYLE_ID)) return;
    const el = document.createElement("style");
    el.id = THUMB_STYLE_ID;
    el.textContent = thumbAnimationCss;
    document.head.appendChild(el);
  }, []);

  const initialValue = initialFeedback ? initialFeedback.helpful : null;

  const [state, setState] = useState<FeedbackState>(
    initialFeedback ? "submitted" : "idle",
  );
  const [value, setValue] = useState<boolean | null>(initialValue);
  const [committedValue, setCommittedValue] = useState<boolean | null>(
    initialValue,
  );
  // At most one reason is selected — the backend takes a single `category`,
  // not a list — but stays an array so `onSubmit`'s `reasons?: string[]`
  // shape (shared with okta-one's own free-form multi-reason taxonomy)
  // doesn't have to change.
  const [selectedReasons, setSelectedReasons] = useState<string[]>([]);
  const [comment, setComment] = useState("");
  const [correctAgentId, setCorrectAgentId] = useState<string | null>(null);
  const [isAgentPickerOpen, setIsAgentPickerOpen] = useState(false);
  const [agentSearch, setAgentSearch] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const feedbackBarRef = useRef<HTMLDivElement>(null);

  const [copied, setCopied] = useState(false);

  const handleCopy = useCallback(async () => {
    if (!copyContent) return;
    await navigator.clipboard.writeText(copyContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 5000);
  }, [copyContent]);

  const isMisrouted =
    misroutedReason !== undefined && selectedReasons.includes(misroutedReason);
  const isMisrouteSubmittable = canReportMisroute(
    misroutedReason,
    actualAgent,
    agentOptions,
  );
  const needsAgentSelection =
    isMisrouted && Boolean(agentOptions?.length) && !correctAgentId;
  const isSameAgent =
    isMisrouted &&
    Boolean(correctAgentId && correctAgentId === actualAgent?.id);
  const canSend =
    (selectedReasons.length > 0 || comment.trim().length > 0) &&
    !needsAgentSelection &&
    (!isMisrouted || isMisrouteSubmittable) &&
    !isSameAgent;
  const filteredAgentOptions = (agentOptions ?? []).filter((option) =>
    option.name
      .toLocaleLowerCase()
      .includes(agentSearch.trim().toLocaleLowerCase()),
  );
  const enabledReasonIndexes = negativeReasons.reduce<number[]>(
    (indexes, reason, index) => {
      if (!isMisrouteReasonDisabled(reason, misroutedReason, actualAgent)) {
        indexes.push(index);
      }
      return indexes;
    },
    [],
  );
  const popoverRef = useRef<HTMLDivElement>(null);

  const thumbDownRef = useRef<HTMLButtonElement>(null);
  const [popoverPos, setPopoverPos] = useState<{
    top: number;
    left: number;
  } | null>(null);

  // Keep the popover inside the viewport and next to its thumbs-down button.
  // It is measured when it opens, and again whenever it resizes (picking the
  // misrouted reason adds the agent picker, which grows it), the window
  // resizes or the chat scrolls, so Send feedback never ends up below the
  // fold. offsetWidth/offsetHeight ignore the open animation's transform,
  // unlike getBoundingClientRect.
  const updatePopoverPosition = useCallback(() => {
    const button = thumbDownRef.current;
    const popover = popoverRef.current;
    if (!button || !popover) return;

    const btn = button.getBoundingClientRect();
    const width = popover.offsetWidth;
    const height = popover.offsetHeight;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    // Horizontal: prefer right of button, fall back to left.
    let left = btn.right + POPOVER_VIEWPORT_GAP;
    if (left + width > vw - POPOVER_VIEWPORT_GAP) {
      left = btn.left - width - POPOVER_VIEWPORT_GAP;
    }
    left = Math.max(
      POPOVER_VIEWPORT_GAP,
      Math.min(left, vw - width - POPOVER_VIEWPORT_GAP),
    );

    // Vertical: bottom-align with button bottom; shift down/up to fit viewport.
    let top = btn.bottom - height;
    if (top < POPOVER_VIEWPORT_GAP) top = btn.top;
    if (top + height > vh - POPOVER_VIEWPORT_GAP) {
      top = vh - height - POPOVER_VIEWPORT_GAP;
    }
    top = Math.max(POPOVER_VIEWPORT_GAP, top);

    setPopoverPos((current) =>
      current?.top === top && current.left === left ? current : { top, left },
    );
  }, []);

  useLayoutEffect(() => {
    if (state !== "popover_open" || !popoverRef.current) return;
    updatePopoverPosition();
    const observer =
      typeof ResizeObserver === "undefined"
        ? null
        : new ResizeObserver(updatePopoverPosition);
    observer?.observe(popoverRef.current);
    window.addEventListener("resize", updatePopoverPosition);
    // The popover is position: fixed, so scrolling the chat (any ancestor
    // scroller, hence capture) would otherwise leave it behind the thumbs-down.
    window.addEventListener("scroll", updatePopoverPosition, true);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", updatePopoverPosition);
      window.removeEventListener("scroll", updatePopoverPosition, true);
    };
  }, [state, updatePopoverPosition]);

  const handleClickAway = useCallback(() => {
    if (state === "popover_open") {
      setValue(committedValue);
      setState(committedValue !== null ? "submitted" : "idle");
      setSelectedReasons([]);
      setComment("");
      setCorrectAgentId(null);
      setIsAgentPickerOpen(false);
      setAgentSearch("");
    }
  }, [committedValue, state]);

  useEffect(() => {
    if (state !== "popover_open") return;

    const focusFrame = window.requestAnimationFrame(() => {
      popoverRef.current
        ?.querySelector<HTMLButtonElement>('[role="radio"]')
        ?.focus();
    });
    return () => window.cancelAnimationFrame(focusFrame);
  }, [state]);

  const closePopoverAndRestoreFocus = useCallback(() => {
    flushSync(handleClickAway);
    feedbackBarRef.current
      ?.querySelector<HTMLButtonElement>('[aria-label="Thumbs down"]')
      ?.focus();
  }, [handleClickAway]);

  const handlePopoverKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    event.stopPropagation();
    if (isAgentPickerOpen) {
      setIsAgentPickerOpen(false);
      popoverRef.current
        ?.querySelector<HTMLButtonElement>(".fb-agent-picker")
        ?.focus();
      return;
    }
    closePopoverAndRestoreFocus();
  };

  useEffect(() => {
    if (state !== "popover_open") return;
    const handleOutsideClick = (event: MouseEvent) => {
      const target = event.target;
      const isSelectMenuClick =
        target instanceof Element && target.closest('[role="listbox"]');

      if (
        isSelectMenuClick ||
        (popoverRef.current && popoverRef.current.contains(target as Node))
      ) {
        return;
      }
      handleClickAway();
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, [handleClickAway, state]);

  // Single-select: choosing a reason replaces any previous selection;
  // choosing the already-selected reason clears it (and, if it was
  // `misroutedReason`, hides the agent picker again).
  const toggleReason = (reason: string) => {
    if (isMisrouteReasonDisabled(reason, misroutedReason, actualAgent)) return;
    setSelectedReasons((prev) => (prev.includes(reason) ? [] : [reason]));
    setCorrectAgentId(null);
    setIsAgentPickerOpen(false);
    setAgentSearch("");
  };

  const handleReasonKeyDown = (
    event: React.KeyboardEvent<HTMLButtonElement>,
    index: number,
  ) => {
    const currentEnabledIndex = enabledReasonIndexes.indexOf(index);
    if (currentEnabledIndex === -1 || enabledReasonIndexes.length === 0) return;
    const lastEnabledIndex = enabledReasonIndexes.length - 1;
    let nextIndex: number | undefined;

    if (event.key === "ArrowDown" || event.key === "ArrowRight") {
      nextIndex =
        enabledReasonIndexes[
          currentEnabledIndex === lastEnabledIndex ? 0 : currentEnabledIndex + 1
        ];
    } else if (event.key === "ArrowUp" || event.key === "ArrowLeft") {
      nextIndex =
        enabledReasonIndexes[
          currentEnabledIndex === 0 ? lastEnabledIndex : currentEnabledIndex - 1
        ];
    } else if (event.key === "Home") {
      nextIndex = enabledReasonIndexes[0];
    } else if (event.key === "End") {
      nextIndex = enabledReasonIndexes[lastEnabledIndex];
    }

    if (nextIndex === undefined) return;
    event.preventDefault();
    setSelectedReasons([negativeReasons[nextIndex]]);
    setCorrectAgentId(null);
    event.currentTarget.parentElement
      ?.querySelectorAll<HTMLButtonElement>('[role="radio"]')
      .item(nextIndex)
      .focus();
  };

  const handleThumbsUp = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setValue(true);
    try {
      await onSubmit({ helpful: true });
      setCommittedValue(true);
      setState("submitted");
    } catch (error) {
      setValue(committedValue);
      throw error;
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleThumbsDown = () => {
    setValue(false);
    setSelectedReasons([]);
    setComment("");
    setCorrectAgentId(null);
    setIsAgentPickerOpen(false);
    setState("popover_open");
  };

  const handleSend = async () => {
    if (!canSend || isSubmitting) return;
    setIsSubmitting(true);
    try {
      await onSubmit({
        helpful: false,
        reasons: selectedReasons.length > 0 ? selectedReasons : undefined,
        text: comment.trim() || undefined,
        correctAgentId: correctAgentId ?? undefined,
      });
      setState("submitted");
      setCommittedValue(false);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <MuiBox
      ref={feedbackBarRef}
      sx={styles.bar}
      role="group"
      aria-label="Response feedback"
    >
      {state === "idle" && (
        <>
          <Tooltip label="Good response">
            <button
              className="fb-thumb-up"
              style={buttonStyles.thumb}
              onClick={handleThumbsUp}
              aria-label="Thumbs up"
              aria-pressed="false"
            >
              <ThumbsUpIcon />
            </button>
          </Tooltip>
          <Tooltip label="Bad response">
            <button
              ref={thumbDownRef}
              className="fb-thumb-down"
              style={buttonStyles.thumb}
              onClick={handleThumbsDown}
              aria-label="Thumbs down"
              aria-pressed="false"
              aria-expanded="false"
              aria-controls={popoverId}
            >
              <ThumbsDownIcon />
            </button>
          </Tooltip>
        </>
      )}

      {state === "popover_open" && (
        <>
          <style>{`
            @keyframes fb-popover-in {
              from { opacity: 0; transform: translateY(10px) scale(0.97); }
              to   { opacity: 1; transform: translateY(0)    scale(1); }
            }
          `}</style>
          <Tooltip label="Good response">
            <button
              className="fb-thumb-up"
              style={buttonStyles.thumb}
              onClick={handleThumbsUp}
              aria-label="Thumbs up"
              aria-pressed="false"
            >
              <ThumbsUpIcon />
            </button>
          </Tooltip>
          <button
            ref={thumbDownRef}
            className="fb-thumb-down"
            style={{ ...buttonStyles.thumb, ...buttonStyles.thumbSelected }}
            aria-label="Thumbs down selected"
            aria-pressed="true"
            aria-expanded="true"
            aria-controls={popoverId}
          >
            <ThumbsDownIcon />
          </button>
          {/* Popover position is calculated in useLayoutEffect to stay within viewport */}
          <MuiBox
            id={popoverId}
            ref={popoverRef}
            role="dialog"
            aria-modal="false"
            aria-label="Report a problem"
            aria-busy={isSubmitting}
            onKeyDown={handlePopoverKeyDown}
            sx={{
              ...styles.popover,
              top: popoverPos?.top ?? -9999,
              left: popoverPos?.left ?? -9999,
              visibility: popoverPos ? "visible" : "hidden",
              animation: popoverPos
                ? "fb-popover-in 0.25s cubic-bezier(0.16, 1, 0.3, 1) both"
                : "none",
            }}
          >
            <MuiBox sx={styles.popoverHeader}>
              <Box
                component="span"
                id={popoverTitleId}
                sx={styles.popoverTitle}
              >
                Report a problem
              </Box>
              <button
                type="button"
                className="fb-close"
                aria-label="Close report a problem"
                onClick={closePopoverAndRestoreFocus}
                style={buttonStyles.closeButton}
              >
                <CloseIcon aria-hidden="true" />
              </button>
            </MuiBox>
            <Box sx={styles.popoverBody}>
              <MuiBox
                sx={styles.optionsList}
                role="radiogroup"
                aria-labelledby={popoverTitleId}
              >
                {negativeReasons.map((reason, index) => (
                  <button
                    key={reason}
                    className="fb-option"
                    role="radio"
                    disabled={isMisrouteReasonDisabled(
                      reason,
                      misroutedReason,
                      actualAgent,
                    )}
                    aria-checked={selectedReasons.includes(reason)}
                    aria-disabled={isMisrouteReasonDisabled(
                      reason,
                      misroutedReason,
                      actualAgent,
                    )}
                    tabIndex={
                      selectedReasons.length === 0
                        ? index === enabledReasonIndexes[0]
                          ? 0
                          : -1
                        : selectedReasons.includes(reason)
                          ? 0
                          : -1
                    }
                    style={
                      isMisrouteReasonDisabled(
                        reason,
                        misroutedReason,
                        actualAgent,
                      )
                        ? {
                            ...buttonStyles.option,
                            ...buttonStyles.optionDisabled,
                            animationDelay: `${index * 50}ms`,
                          }
                        : selectedReasons.includes(reason)
                          ? {
                              ...buttonStyles.option,
                              ...buttonStyles.optionSelected,
                              animationDelay: `${index * 50}ms`,
                            }
                          : {
                              ...buttonStyles.option,
                              animationDelay: `${index * 50}ms`,
                            }
                    }
                    onClick={() => toggleReason(reason)}
                    onKeyDown={(event) => handleReasonKeyDown(event, index)}
                  >
                    {reason}
                  </button>
                ))}
              </MuiBox>
              {isMisrouted && agentOptions && agentOptions.length > 0 && (
                <Box sx={styles.agentSelect}>
                  {actualAgent ? (
                    <div className="fb-actual-agent">
                      <span>Actual agent</span>
                      <strong>{actualAgent.name}</strong>
                    </div>
                  ) : null}
                  <span id={agentPickerLabelId}>{agentPickerLabel}</span>
                  <button
                    type="button"
                    className="fb-agent-picker"
                    aria-controls={agentOptionsId}
                    aria-expanded={isAgentPickerOpen}
                    aria-haspopup="listbox"
                    aria-labelledby={`${agentPickerLabelId} ${agentPickerValueId}`}
                    onClick={() => setIsAgentPickerOpen((open) => !open)}
                  >
                    <span id={agentPickerValueId}>
                      {agentOptions.find(
                        (option) => option.id === correctAgentId,
                      )?.name ?? "Choose a skill"}
                    </span>
                    <ExpandMoreIcon aria-hidden="true" />
                  </button>
                  {isAgentPickerOpen && (
                    <div id={agentOptionsId} className="fb-agent-options">
                      <input
                        type="search"
                        value={agentSearch}
                        onChange={(event) => setAgentSearch(event.target.value)}
                        placeholder="Search agents"
                        aria-label="Search expected agents"
                        className="fb-agent-search"
                      />
                      <div role="listbox" aria-labelledby={agentPickerLabelId}>
                        {filteredAgentOptions.map((option) => (
                          <button
                            key={option.id}
                            type="button"
                            role="option"
                            aria-selected={option.id === correctAgentId}
                            onClick={() => {
                              setCorrectAgentId(option.id);
                              setIsAgentPickerOpen(false);
                              window.requestAnimationFrame(() => {
                                popoverRef.current
                                  ?.querySelector<HTMLButtonElement>(
                                    ".fb-agent-picker",
                                  )
                                  ?.focus();
                              });
                            }}
                          >
                            {option.name}
                          </button>
                        ))}
                      </div>
                      {filteredAgentOptions.length === 0 ? (
                        <span className="fb-agent-empty" role="status">
                          No agents found
                        </span>
                      ) : null}
                    </div>
                  )}
                  {isSameAgent ? (
                    <span className="fb-agent-error" role="alert">
                      Correct skill must be different from the actual skill.
                    </span>
                  ) : null}
                </Box>
              )}
              <textarea
                className="fb-comment"
                aria-label="Additional feedback (optional)"
                placeholder="Tell us more ..."
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                style={buttonStyles.textarea}
              />
              {disclaimer && (
                <Box component="p" sx={styles.disclaimer}>
                  {disclaimer}
                </Box>
              )}
            </Box>
            <button
              className="fb-send"
              onClick={handleSend}
              disabled={!canSend || isSubmitting}
              style={
                canSend && !isSubmitting
                  ? buttonStyles.sendButton
                  : {
                      ...buttonStyles.sendButton,
                      ...buttonStyles.sendButtonDisabled,
                    }
              }
            >
              Send feedback
            </button>
            <MuiBox
              component="span"
              role="status"
              aria-live="polite"
              sx={styles.visuallyHidden}
            >
              {isSubmitting ? "Submitting feedback" : ""}
            </MuiBox>
          </MuiBox>
        </>
      )}

      {state === "submitted" && (
        <>
          <Tooltip label="Good response">
            <button
              className="fb-thumb-up"
              style={
                value === true
                  ? { ...buttonStyles.thumb, ...buttonStyles.thumbSelected }
                  : buttonStyles.thumb
              }
              onClick={handleThumbsUp}
              disabled={isSubmitting}
              aria-label="Thumbs up"
              aria-pressed={value === true}
            >
              <ThumbsUpIcon />
            </button>
          </Tooltip>
          <Tooltip label="Bad response">
            <button
              ref={thumbDownRef}
              className="fb-thumb-down"
              style={
                value === false
                  ? { ...buttonStyles.thumb, ...buttonStyles.thumbSelected }
                  : buttonStyles.thumb
              }
              onClick={handleThumbsDown}
              aria-label="Thumbs down"
              aria-pressed={value === false}
              aria-expanded="false"
              aria-controls={popoverId}
            >
              <ThumbsDownIcon />
            </button>
          </Tooltip>
        </>
      )}

      {copyContent && (
        <Tooltip label={copied ? "Copied" : "Copy response"}>
          <button
            className="fb-copy"
            style={buttonStyles.thumb}
            onClick={handleCopy}
            aria-label={copied ? "Copied" : "Copy response"}
          >
            {copied ? <CheckIcon /> : <CopyIcon />}
          </button>
        </Tooltip>
      )}

      {state === "submitted" && (
        <Box component="span" sx={styles.thanksText} role="status">
          Thanks for your feedback!
        </Box>
      )}
    </MuiBox>
  );
};
