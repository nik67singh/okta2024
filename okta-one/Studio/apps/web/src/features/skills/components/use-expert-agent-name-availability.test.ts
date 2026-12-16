import { act, renderHook } from "@testing-library/react";
import { apiClient } from "@/lib/apiClient";
import { createExpertAgentNewTranslations as t } from "./create-expert-agent-new/translations";
import { useExpertAgentNameAvailability } from "./use-expert-agent-name-availability";

jest.mock("@/lib/apiClient", () => ({
  apiClient: { skills: { nameExists: jest.fn() } },
}));

const checkName = jest.mocked(apiClient.skills.nameExists);
const advance = async (ms = 2_000) => {
  await act(async () => {
    jest.advanceTimersByTime(ms);
  });
};

beforeEach(() => {
  jest.useFakeTimers();
  checkName.mockReset().mockResolvedValue(false);
});

afterEach(() => {
  jest.clearAllTimers();
  jest.useRealTimers();
});

it("waits two seconds after the last name change and trims the request", async () => {
  const { rerender, result } = renderHook(
    ({ name }) => useExpertAgentNameAvailability(name),
    { initialProps: { name: "S" } },
  );
  await advance(1_999);
  expect(checkName).not.toHaveBeenCalled();
  rerender({ name: "  Support  " });
  await advance(1_999);
  expect(checkName).not.toHaveBeenCalled();
  await advance(1);
  expect(checkName).toHaveBeenCalledTimes(1);
  expect(checkName).toHaveBeenCalledWith(
    { skill_name: "Support", exclude_skill_id: undefined },
    expect.any(AbortSignal),
  );
  expect(result.current).toEqual({ isChecking: false, error: undefined });
});

it("excludes the current agent and rechecks when its ID changes", async () => {
  const { rerender } = renderHook(
    ({ skillId }) => useExpertAgentNameAvailability("Support", skillId),
    { initialProps: { skillId: "agent-1" } },
  );
  await advance();
  expect(checkName).toHaveBeenLastCalledWith(
    { skill_name: "Support", exclude_skill_id: "agent-1" },
    expect.any(AbortSignal),
  );
  rerender({ skillId: "agent-2" });
  await advance();
  expect(checkName).toHaveBeenLastCalledWith(
    { skill_name: "Support", exclude_skill_id: "agent-2" },
    expect.any(AbortSignal),
  );
});

it("skips blank names and clears a previous duplicate error immediately", async () => {
  checkName.mockResolvedValue(true);
  const { result, rerender } = renderHook(
    ({ name }) => useExpertAgentNameAvailability(name),
    { initialProps: { name: "Support" } },
  );
  await advance();
  expect(result.current.error).toBe(t.validation.expertAgentNameExists());
  rerender({ name: "   " });
  expect(result.current.error).toBeUndefined();
  await advance();
  expect(checkName).toHaveBeenCalledTimes(1);
});

it("validates excessive length without issuing a request", async () => {
  const { result } = renderHook(() =>
    useExpertAgentNameAvailability("a".repeat(101)),
  );
  await advance();
  expect(checkName).not.toHaveBeenCalled();
  expect(result.current.error).toBe(t.validation.expertAgentNameTooLong());
});

it("shows a checking state and ignores an obsolete response even if cancellation is ignored", async () => {
  let finish!: (exists: boolean) => void;
  checkName.mockReturnValueOnce(
    new Promise((resolve) => {
      finish = resolve;
    }),
  );
  const { result, rerender } = renderHook(
    ({ name }) => useExpertAgentNameAvailability(name),
    { initialProps: { name: "Original" } },
  );
  await advance();
  expect(result.current.isChecking).toBe(true);
  const oldSignal = checkName.mock.calls[0][1];
  rerender({ name: "New name" });
  expect(oldSignal?.aborted).toBe(true);
  expect(result.current).toEqual({ isChecking: false, error: undefined });
  await advance();
  await act(async () => {
    finish(true);
  });
  expect(result.current.error).toBeUndefined();
  expect(result.current.isChecking).toBe(false);
});

it("reports lookup failures rather than assuming the name is available", async () => {
  checkName.mockRejectedValue(new Error("Network unavailable"));
  const { result } = renderHook(() =>
    useExpertAgentNameAvailability("Support"),
  );
  await advance();
  expect(result.current).toEqual({
    isChecking: false,
    error: t.validation.expertAgentNameCheckFailed(),
  });
});

it("cancels pending timers and in-flight requests when unmounted", async () => {
  const first = renderHook(() => useExpertAgentNameAvailability("Support"));
  first.unmount();
  await advance();
  expect(checkName).not.toHaveBeenCalled();

  let reject!: (error: Error) => void;
  checkName.mockReturnValueOnce(
    new Promise((_, rejectRequest) => {
      reject = rejectRequest;
    }),
  );
  const second = renderHook(() => useExpertAgentNameAvailability("Support"));
  await advance();
  const signal = checkName.mock.calls[0][1];
  second.unmount();
  expect(signal?.aborted).toBe(true);
  await act(async () => {
    reject(new DOMException("Aborted", "AbortError"));
  });
});
