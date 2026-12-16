import { useLayoutEffect, type RefObject } from "react";

const MAX_INPUT_HEIGHT = 200;
const MIN_INPUT_HEIGHT = 48;
const BOTTOM_CLEARANCE = 24;

function visibleBoundaryBottom(element: HTMLElement) {
  const viewport = window.visualViewport;
  let boundary = viewport
    ? viewport.offsetTop + viewport.height
    : window.innerHeight;
  let ancestor = element.parentElement;

  while (ancestor) {
    const { overflowY } = window.getComputedStyle(ancestor);
    if (overflowY === "auto" || overflowY === "scroll") {
      boundary = Math.min(boundary, ancestor.getBoundingClientRect().bottom);
      break;
    }
    ancestor = ancestor.parentElement;
  }

  return boundary;
}

export function calculateUtteranceInputHeight({
  boundaryBottom,
  composerHeight,
  currentInputHeight,
  inputTop,
  scrollHeight,
}: {
  boundaryBottom: number;
  composerHeight: number;
  currentInputHeight: number;
  inputTop: number;
  scrollHeight: number;
}) {
  const reservedHeight = Math.max(0, composerHeight - currentInputHeight);
  const availableHeight =
    boundaryBottom - inputTop - reservedHeight - BOTTOM_CLEARANCE;
  const maximumHeight = Math.max(
    MIN_INPUT_HEIGHT,
    Math.min(MAX_INPUT_HEIGHT, Math.floor(availableHeight)),
  );

  return {
    height: Math.min(Math.max(MIN_INPUT_HEIGHT, scrollHeight), maximumHeight),
    maximumHeight,
  };
}

/** Keeps the utterance composer visible while long input scrolls internally. */
export function useBoundedUtteranceInput(
  inputRef: RefObject<HTMLTextAreaElement | null>,
  composerRef: RefObject<HTMLElement | null>,
  value: string,
) {
  useLayoutEffect(() => {
    const input = inputRef.current;
    const composer = composerRef.current;
    if (!input || !composer) return;

    let frame = 0;
    let shouldGrowToContent = false;
    let previousMaximumHeight = 0;
    const resize = (growToContent = false) => {
      shouldGrowToContent ||= growToContent;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const measure = () => {
          const inputRect = input.getBoundingClientRect();
          const composerRect = composer.getBoundingClientRect();
          return calculateUtteranceInputHeight({
            boundaryBottom: visibleBoundaryBottom(input),
            composerHeight: composerRect.height,
            currentInputHeight: inputRect.height,
            inputTop: inputRect.top,
            scrollHeight: input.scrollHeight,
          });
        };
        let dimensions = measure();
        const availableSpaceGrew =
          previousMaximumHeight > 0 &&
          dimensions.maximumHeight > previousMaximumHeight;
        const fitContent = shouldGrowToContent || availableSpaceGrew;

        if (fitContent) {
          input.style.height = "auto";
          dimensions = measure();
        }

        const { height, maximumHeight } = dimensions;

        input.style.minHeight = `${Math.min(80, maximumHeight)}px`;
        input.style.setProperty(
          "--utterance-input-max-height",
          `${maximumHeight}px`,
        );
        input.style.setProperty(
          "max-block-size",
          `${maximumHeight}px`,
          "important",
        );
        input.style.setProperty(
          "max-height",
          `${maximumHeight}px`,
          "important",
        );
        input.style.setProperty("overflow-y", "auto", "important");
        input.style.height = `${
          fitContent
            ? height
            : Math.min(input.getBoundingClientRect().height, maximumHeight)
        }px`;
        previousMaximumHeight = maximumHeight;
        shouldGrowToContent = false;
      });
    };

    resize(true);
    const observer =
      typeof ResizeObserver === "undefined"
        ? undefined
        : new ResizeObserver(() => resize());
    observer?.observe(composer);
    const handleViewportResize = () => resize();
    window.addEventListener("resize", handleViewportResize);
    window.visualViewport?.addEventListener("resize", handleViewportResize);

    return () => {
      cancelAnimationFrame(frame);
      observer?.disconnect();
      window.removeEventListener("resize", handleViewportResize);
      window.visualViewport?.removeEventListener(
        "resize",
        handleViewportResize,
      );
    };
  }, [composerRef, inputRef, value]);
}
