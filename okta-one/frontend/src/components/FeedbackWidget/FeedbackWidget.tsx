'use client';

import {
  FC,
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react';
import { Box } from '@okta/odyssey-react-mui';
import {
  ThumbsUpIcon,
  ThumbsDownIcon,
  CopyIcon,
  CheckIcon,
} from '@okta/odyssey-react-mui/icons';
import {
  styles,
  buttonStyles,
  thumbAnimationCss,
} from './FeedbackWidget.styles';
import { Tooltip } from '@/components/Tooltip';

const NEGATIVE_REASONS = [
  'Personalization issue',
  'Not factually correct',
  'Safety concern',
  'Missing content',
  'Slow or buggy',
];

type FeedbackState = 'idle' | 'popover_open' | 'submitted';

export namespace FeedbackWidget {
  export interface Props {
    initialFeedback?: MessageFeedback | null;
    onSubmit: (payload: {
      helpful: boolean;
      reasons?: string[];
      text?: string;
    }) => Promise<void>;
    copyContent?: string;
  }
}

const THUMB_STYLE_ID = 'fb-thumb-animations';

export const FeedbackWidget: FC<FeedbackWidget.Props> = ({
  initialFeedback,
  onSubmit,
  copyContent,
}) => {
  // Inject thumb animation CSS once into document.head — shared across all
  // FeedbackWidget instances so the same keyframes aren't duplicated per message.
  useLayoutEffect(() => {
    if (document.getElementById(THUMB_STYLE_ID)) return;
    const el = document.createElement('style');
    el.id = THUMB_STYLE_ID;
    el.textContent = thumbAnimationCss;
    document.head.appendChild(el);
  }, []);

  const initialValue = initialFeedback ? initialFeedback.helpful : null;

  const [state, setState] = useState<FeedbackState>(
    initialFeedback ? 'submitted' : 'idle'
  );
  const [value, setValue] = useState<boolean | null>(initialValue);
  const [committedValue, setCommittedValue] = useState<boolean | null>(
    initialValue
  );
  const [selectedReasons, setSelectedReasons] = useState<string[]>([]);
  const [comment, setComment] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const [copied, setCopied] = useState(false);

  const handleCopy = useCallback(async () => {
    if (!copyContent) return;
    await navigator.clipboard.writeText(copyContent);
    setCopied(true);
    setTimeout(() => setCopied(false), 5000);
  }, [copyContent]);

  const canSend = selectedReasons.length > 0 || comment.trim().length > 0;
  const popoverRef = useRef<HTMLDivElement>(null);

  const thumbDownRef = useRef<HTMLButtonElement>(null);
  const [popoverPos, setPopoverPos] = useState<{
    top: number;
    left: number;
  } | null>(null);

  // Compute popover position after render so it stays within the viewport
  useLayoutEffect(() => {
    if (state !== 'popover_open') return;
    if (!thumbDownRef.current || !popoverRef.current) return;

    const btn = thumbDownRef.current.getBoundingClientRect();
    const pop = popoverRef.current.getBoundingClientRect();
    const GAP = 8;
    const vw = window.innerWidth;
    const vh = window.innerHeight;

    // Horizontal: prefer right of button, fall back to left
    let left = btn.right + GAP;
    if (left + pop.width > vw - GAP) {
      left = btn.left - pop.width - GAP;
    }
    left = Math.max(GAP, Math.min(left, vw - pop.width - GAP));

    // Vertical: bottom-align with button bottom; shift down/up to fit viewport
    let top = btn.bottom - pop.height;
    if (top < GAP) top = btn.top;
    if (top + pop.height > vh - GAP) top = vh - pop.height - GAP;
    top = Math.max(GAP, top);

    setPopoverPos({ top, left });
  }, [state]);

  const handleClickAway = useCallback(() => {
    if (state === 'popover_open') {
      setValue(committedValue);
      setState(committedValue !== null ? 'submitted' : 'idle');
      setSelectedReasons([]);
      setComment('');
    }
  }, [committedValue, state]);

  // Close popover on click outside — no overlay needed
  useEffect(() => {
    if (state !== 'popover_open') return;
    const handleOutsideClick = (e: MouseEvent) => {
      if (
        popoverRef.current &&
        !popoverRef.current.contains(e.target as Node)
      ) {
        handleClickAway();
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => document.removeEventListener('mousedown', handleOutsideClick);
  }, [handleClickAway, state]);

  const toggleReason = (reason: string) => {
    setSelectedReasons((prev) =>
      prev.includes(reason)
        ? prev.filter((r) => r !== reason)
        : [...prev, reason]
    );
  };

  const handleThumbsUp = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    setValue(true);
    setState('submitted');
    try {
      await onSubmit({ helpful: true });
      setCommittedValue(true);
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleThumbsDown = () => {
    setValue(false);
    setSelectedReasons([]);
    setComment('');
    setState('popover_open');
  };

  const handleSend = async () => {
    if (!canSend || isSubmitting) return;
    setIsSubmitting(true);
    try {
      await onSubmit({
        helpful: false,
        reasons: selectedReasons.length > 0 ? selectedReasons : undefined,
        text: comment.trim() || undefined,
      });
      setState('submitted');
      setCommittedValue(false);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Box sx={styles.bar}>
      {state === 'idle' && (
        <>
          <Tooltip label="Good response">
            <button
              className="fb-thumb-up"
              style={buttonStyles.thumb}
              onClick={handleThumbsUp}
              aria-label="Thumbs up"
            >
              <ThumbsUpIcon />
            </button>
          </Tooltip>
          <Tooltip label="Bad response">
            <button
              className="fb-thumb-down"
              style={buttonStyles.thumb}
              onClick={handleThumbsDown}
              aria-label="Thumbs down"
            >
              <ThumbsDownIcon />
            </button>
          </Tooltip>
        </>
      )}

      {state === 'popover_open' && (
        <>
          <style>{`
            @keyframes fb-popover-in {
              from { opacity: 0; transform: translateY(10px) scale(0.97); }
              to   { opacity: 1; transform: translateY(0)    scale(1); }
            }
          `}</style>
          <Box sx={styles.popoverWrapper}>
            <Tooltip label="Good response">
              <button
                className="fb-thumb-up"
                style={buttonStyles.thumb}
                onClick={handleThumbsUp}
                aria-label="Thumbs up"
              >
                <ThumbsUpIcon />
              </button>
            </Tooltip>
            <button
              ref={thumbDownRef}
              style={{ ...buttonStyles.thumb, ...buttonStyles.thumbSelected }}
              aria-label="Thumbs down selected"
            >
              <ThumbsDownIcon />
            </button>
          </Box>
          {/* Popover position is calculated in useLayoutEffect to stay within viewport */}
          <Box
            ref={popoverRef}
            sx={{
              ...styles.popover,
              top: popoverPos?.top ?? -9999,
              left: popoverPos?.left ?? -9999,
              visibility: popoverPos ? 'visible' : 'hidden',
              animation: popoverPos
                ? 'fb-popover-in 0.25s cubic-bezier(0.16, 1, 0.3, 1) both'
                : 'none',
            }}
          >
            <Box component="span" sx={styles.popoverTitle}>
              What felt off?
            </Box>
            <Box sx={styles.optionsList}>
              {NEGATIVE_REASONS.map((reason, index) => (
                <button
                  key={reason}
                  className="fb-option"
                  style={
                    selectedReasons.includes(reason)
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
                >
                  {reason}
                </button>
              ))}
            </Box>
            <textarea
              placeholder="Tell us more ..."
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              style={buttonStyles.textarea}
            />
            <button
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
          </Box>
        </>
      )}

      {state === 'submitted' && (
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
            >
              <ThumbsUpIcon />
            </button>
          </Tooltip>
          <Tooltip label="Bad response">
            <button
              className="fb-thumb-down"
              style={
                value === false
                  ? { ...buttonStyles.thumb, ...buttonStyles.thumbSelected }
                  : buttonStyles.thumb
              }
              onClick={handleThumbsDown}
              aria-label="Thumbs down"
            >
              <ThumbsDownIcon />
            </button>
          </Tooltip>
        </>
      )}

      {copyContent && (
        <Tooltip label={copied ? 'Copied' : 'Copy response'}>
          <button
            className="fb-copy"
            style={buttonStyles.thumb}
            onClick={handleCopy}
            aria-label={copied ? 'Copied' : 'Copy response'}
          >
            {copied ? <CheckIcon /> : <CopyIcon />}
          </button>
        </Tooltip>
      )}

      {state === 'submitted' && (
        <Box component="span" sx={styles.thanksText}>
          Thanks for your feedback!
        </Box>
      )}
    </Box>
  );
};
