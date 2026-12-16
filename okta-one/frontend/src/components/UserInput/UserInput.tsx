'use client';

import {
  forwardRef,
  FormEventHandler,
  KeyboardEventHandler,
  useCallback,
  useEffect,
  useId,
  useImperativeHandle,
  useRef,
  useState,
} from 'react';
import {
  styles,
  getCharCountSx,
  getButtonContainerSx,
  getWaveformBarSx,
} from './UserInput.styles';
import { Tooltip } from '@/components/Tooltip';
import { Box, Form } from '@okta/odyssey-react-mui';
import { CheckIcon, CloseIcon, SendIcon } from '@okta/odyssey-react-mui/icons';
import { IconButton } from '@mui/material';
import { HueNeutral900, HueNeutralWhite } from '@okta/odyssey-design-tokens';
import { useSpeechRecognition } from '@/hooks/useSpeechRecognition';

/**
 * Window event that asks the active composer to take focus. Dispatched by the
 * "New Chat" control (which lives outside this component's subtree) so the
 * input becomes active even when no remount occurs.
 */
export const FOCUS_COMPOSER_EVENT = 'okta1:focus-composer';

// Microphone icon — not available in the Odyssey icon set
const MicIcon = () => (
  <svg
    width="20"
    height="20"
    viewBox="0 0 24 24"
    fill="currentColor"
    aria-hidden="true"
  >
    <path d="M12 14c1.66 0 3-1.34 3-3V5c0-1.66-1.34-3-3-3S9 3.34 9 5v6c0 1.66 1.34 3 3 3zm-1-9c0-.55.45-1 1-1s1 .45 1 1v6c0 .55-.45 1-1 1s-1-.45-1-1V5zm6 6c0 2.76-2.24 5-5 5s-5-2.24-5-5H5c0 3.53 2.61 6.43 6 6.92V21h2v-3.08c3.39-.49 6-3.39 6-6.92h-2z" />
  </svg>
);

const WAVEFORM_BAR_COUNT = 60;

export namespace UserInput {
  export interface Props {
    onSubmit: PromptHandler;
    placeholder: string;
    disabled?: boolean;
  }
  export interface Handle {
    fill: (text: string) => void;
    submit: (text: string) => void;
  }
}

export const UserInput = forwardRef<UserInput.Handle, UserInput.Props>(
  function UserInput({ onSubmit: handler, disabled, placeholder }, ref) {
    const inputId = useId();
    const formId = useId();
    const textareaRef = useRef<HTMLTextAreaElement>(null);
    const [hasValue, setHasValue] = useState(false);
    const [charCount, setCharCount] = useState(0);
    const [isMultiLine, setIsMultiLine] = useState(false);
    const textBeforeRecordingRef = useRef('');
    const isRecordingRef = useRef(false);
    const wasRecordingRef = useRef(false);

    const resizeTextarea = useCallback(() => {
      if (isRecordingRef.current) return;
      const el = textareaRef.current;
      if (!el) return;
      el.style.height = 'auto';
      const sh = el.scrollHeight;
      el.style.height = `${sh}px`;
      const computed = window.getComputedStyle(el);
      const oneLineHeight =
        parseFloat(computed.paddingTop) +
        parseFloat(computed.lineHeight) +
        parseFloat(computed.paddingBottom);
      setIsMultiLine(sh > oneLineHeight);
    }, []);

    // Imperatively update the textarea value and sync related state.
    // Used for dictation since programmatic value changes don't fire onInput.
    const updateTextarea = useCallback(
      (value: string) => {
        if (!textareaRef.current) return;
        textareaRef.current.value = value;
        setHasValue(value.length > 0);
        setCharCount(value.length);
        resizeTextarea();
      },
      [resizeTextarea]
    );

    useImperativeHandle(
      ref,
      () => ({
        fill: (text: string) => {
          updateTextarea(text);
          requestAnimationFrame(() => textareaRef.current?.focus());
        },
        submit: (text: string) => {
          updateTextarea(text);
          requestAnimationFrame(() =>
            textareaRef.current?.form?.requestSubmit()
          );
        },
      }),
      [updateTextarea]
    );

    const { isRecording, isSupported, start, confirm, cancel } =
      useSpeechRecognition({
        onTranscriptUpdate: useCallback(
          (transcript: string) => {
            const base = textBeforeRecordingRef.current.trimEnd();
            const newValue = base ? `${base} ${transcript}` : transcript;
            updateTextarea(newValue);
          },
          [updateTextarea]
        ),
        onCommit: useCallback(
          (finalTranscript: string) => {
            const base = textBeforeRecordingRef.current.trimEnd();
            const newValue = (
              base ? `${base} ${finalTranscript}` : finalTranscript
            ).trim();
            updateTextarea(newValue);
            textareaRef.current?.focus();
          },
          [updateTextarea]
        ),
        onCancel: useCallback(() => {
          updateTextarea(textBeforeRecordingRef.current);
          textareaRef.current?.focus();
        }, [updateTextarea]),
      });

    const showWaveform = isRecording;

    // Keep the ref in sync and lock height to single-line while recording.
    // Once recording ends, resize to fit the committed transcript.
    useEffect(() => {
      isRecordingRef.current = isRecording;
      if (isRecording && textareaRef.current) {
        wasRecordingRef.current = true;
        textareaRef.current.style.height = 'auto';
      } else if (!isRecording && wasRecordingRef.current) {
        wasRecordingRef.current = false;
        resizeTextarea();
      }
    }, [isRecording, resizeTextarea]);

    // Stop recording if the composer becomes disabled (e.g. response is streaming)
    useEffect(() => {
      if (disabled && isRecording) cancel();
    }, [disabled, isRecording, cancel]);

    const handleMicClick = useCallback(() => {
      textBeforeRecordingRef.current = textareaRef.current?.value ?? '';
      start();
    }, [start]);

    const handleInput = useCallback(
      (e: React.FormEvent<HTMLTextAreaElement>) => {
        resizeTextarea();
        const val = e.currentTarget.value;
        setHasValue(val.length > 0);
        setCharCount(val.length);
      },
      [resizeTextarea]
    );

    // Deferred via requestAnimationFrame so it runs *after* the App Router's
    // post-navigation focus reset, which otherwise steals focus on a fresh
    // client-side transition.
    const focusInput = useCallback(() => {
      requestAnimationFrame(() => textareaRef.current?.focus());
    }, []);

    // Keep the composer ready to type: focus on mount (e.g. right after a
    // "New chat" navigation) and whenever it transitions from busy (a response
    // streaming) back to idle, so the user can keep firing off messages without
    // clicking back into the box.
    useEffect(() => {
      if (!disabled) focusInput();
    }, [disabled, focusInput]);

    // The "New Chat" button lives in the persistent sidebar, so clicking it when
    // already on the landing page does not remount this input (mount-focus never
    // fires). It dispatches this event so the composer is focused regardless of
    // whether a navigation/remount actually happened.
    useEffect(() => {
      window.addEventListener(FOCUS_COMPOSER_EVENT, focusInput);
      return () => window.removeEventListener(FOCUS_COMPOSER_EVENT, focusInput);
    }, [focusInput]);

    const onSubmitHandler: FormEventHandler<HTMLFormElement> = useCallback(
      (event) => {
        event.preventDefault();
        if (disabled || isRecording) return;
        const { currentTarget: form } = event;
        const formData = new FormData(form);
        const prompt = formData.get(inputId);
        if (!prompt) return;
        handler(`${prompt}`, form);
        form.reset();
        if (textareaRef.current) {
          textareaRef.current.style.height = 'auto';
        }
        setHasValue(false);
        setCharCount(0);
        setIsMultiLine(false);
        // The textarea stays enabled through the send, so focus is retained —
        // re-assert it defensively in case a re-render moved focus.
        textareaRef.current?.focus();
      },
      [inputId, handler, disabled, isRecording]
    );

    const handleKeyDown: KeyboardEventHandler<HTMLTextAreaElement> =
      useCallback(
        (e) => {
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            if (disabled || isRecording) return;
            e.currentTarget.form?.requestSubmit();
          }
        },
        [disabled, isRecording]
      );

    // Textarea right padding depends on how many buttons are visible
    const textareaPaddingRight =
      isRecording || (hasValue && isSupported)
        ? '96px'
        : hasValue || isSupported
          ? '52px'
          : '12px';

    const buttonContainerSx = getButtonContainerSx(isMultiLine);

    // Shared styles for the "dark filled circle" action buttons (send, confirm)
    const darkCircleButtonSx = {
      borderRadius: '100%',
      color: HueNeutralWhite,
      transition: 'color 0.2s',
      '&:hover': { backgroundColor: 'transparent' },
      '&::before': {
        content: '""',
        position: 'absolute',
        inset: 0,
        borderRadius: '50%',
        backgroundColor: HueNeutral900,
        transform: 'scale(1)',
        zIndex: 0,
      },
      '& svg': { position: 'relative', zIndex: 1 },
    };

    return (
      <Box sx={styles.root}>
        <Form id={formId} name={formId} onSubmit={onSubmitHandler}>
          <div className="input-wrapper">
            <textarea
              ref={textareaRef}
              name={inputId}
              required
              autoComplete="off"
              placeholder={isRecording ? '' : placeholder}
              rows={1}
              disabled={disabled}
              readOnly={isRecording}
              onInput={handleInput}
              onKeyDown={handleKeyDown}
              style={{
                paddingRight: textareaPaddingRight,
                opacity: showWaveform ? 0 : 1,
                transition: 'opacity 0.15s ease',
              }}
            />

            {/* Animated waveform — visible while the mic is active before speech is detected */}
            {showWaveform && (
              <Box sx={styles.waveformContainer}>
                {Array.from({ length: WAVEFORM_BAR_COUNT }, (_, i) => (
                  <Box key={i} sx={getWaveformBarSx(i)} />
                ))}
              </Box>
            )}

            {isMultiLine && charCount >= 800 && !isRecording && (
              <Box component="div" sx={getCharCountSx(charCount)}>
                {charCount}/1000 character limit
              </Box>
            )}

            {isRecording ? (
              <Box sx={buttonContainerSx}>
                {/* Cancel — discards the dictation and reverts to previous text */}
                <Tooltip label="Cancel">
                  <IconButton
                    type="button"
                    onClick={cancel}
                    aria-label="Cancel recording"
                    sx={{
                      borderRadius: '100%',
                      color: HueNeutral900,
                      '&:hover': { backgroundColor: 'transparent' },
                    }}
                  >
                    <CloseIcon />
                  </IconButton>
                </Tooltip>

                {/* Confirm — stops recording and commits the transcript */}
                <Tooltip label="Done">
                  <IconButton
                    type="button"
                    onClick={confirm}
                    aria-label="Confirm recording"
                    sx={darkCircleButtonSx}
                  >
                    <CheckIcon />
                  </IconButton>
                </Tooltip>
              </Box>
            ) : hasValue || isSupported ? (
              <Box sx={buttonContainerSx}>
                {/* Mic — hidden when the browser doesn't support Web Speech API */}
                {isSupported && (
                  <Tooltip label="Dictate">
                    <IconButton
                      type="button"
                      onClick={handleMicClick}
                      disabled={disabled}
                      aria-label="Start dictation"
                      sx={{
                        borderRadius: '100%',
                        color: HueNeutral900,
                        '&:hover': { backgroundColor: 'transparent' },
                      }}
                    >
                      <MicIcon />
                    </IconButton>
                  </Tooltip>
                )}

                {/* Submit — only rendered when the input has content */}
                {hasValue && (
                  <IconButton
                    type="submit"
                    disabled={disabled}
                    sx={{
                      ...darkCircleButtonSx,
                      transition:
                        'transform 0.35s cubic-bezier(0.34, 1.56, 0.64, 1)',
                      '&:hover:not(:disabled) svg': {
                        animation: 'flyOut 0.55s ease',
                      },
                      '@keyframes flyOut': {
                        '0%': { transform: 'translate(0, 0)', opacity: 1 },
                        '30%': {
                          transform: 'translate(140%, -140%)',
                          opacity: 0,
                        },
                        '31%': {
                          transform: 'translate(-140%, 140%)',
                          opacity: 0,
                        },
                        '100%': { transform: 'translate(0, 0)', opacity: 1 },
                      },
                    }}
                  >
                    <SendIcon />
                  </IconButton>
                )}
              </Box>
            ) : null}
          </div>
        </Form>
      </Box>
    );
  }
);
