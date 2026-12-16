import React from "react";
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ThinkingSteps } from "@/features/chat/components/thread/messages/ai";

const step = { node: "agent", text: "Checking policy context" };

describe("ThinkingSteps", () => {
  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("does not start timers for inactive historical rows", () => {
    vi.useFakeTimers();

    render(
      <ThinkingSteps
        isActive={false}
        isLoading={false}
        persistedSteps={[step]}
      />,
    );

    expect(vi.getTimerCount()).toBe(0);
    expect(screen.getByText("Thought")).toBeInTheDocument();
  });

  it("starts one timer only for the active loading row", () => {
    vi.useFakeTimers();
    const { rerender } = render(
      <ThinkingSteps
        isActive={true}
        isLoading={true}
        liveSteps={[step]}
      />,
    );

    expect(vi.getTimerCount()).toBe(1);

    rerender(
      <ThinkingSteps
        isActive={true}
        isLoading={true}
        liveSteps={[{ ...step, text: "Still checking" }]}
      />,
    );

    expect(vi.getTimerCount()).toBe(1);
  });

  it("clears the active timer when thinking stops and keeps elapsed time", () => {
    vi.useFakeTimers();
    const { rerender } = render(
      <ThinkingSteps
        isActive={true}
        isLoading={true}
        liveSteps={[step]}
      />,
    );

    act(() => {
      vi.advanceTimersByTime(2500);
    });

    rerender(
      <ThinkingSteps
        isActive={false}
        isLoading={false}
        liveSteps={[]}
      />,
    );

    expect(vi.getTimerCount()).toBe(0);
    expect(screen.getByText("Thought")).toBeInTheDocument();
    expect(screen.getByText("2s")).toBeInTheDocument();
  });

  it("clears the active timer on unmount", () => {
    vi.useFakeTimers();
    const { unmount } = render(
      <ThinkingSteps
        isActive={true}
        isLoading={true}
        liveSteps={[step]}
      />,
    );

    expect(vi.getTimerCount()).toBe(1);
    unmount();
    expect(vi.getTimerCount()).toBe(0);
  });
});
