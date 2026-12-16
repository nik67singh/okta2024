import { act, renderHook } from "@testing-library/react";
import { apiClient } from "@/lib/apiClient";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import { useCollisionCheck } from "./use-collision-check";

const mockReject = jest.fn();
const mockAccept = jest.fn();
let mockGuardActive = false;
const mockGuard = jest.fn();
jest.mock("next-navigation-guard", () => ({
  useNavigationGuard: (options: unknown) => {
    mockGuard(options);
    return { active: mockGuardActive, accept: mockAccept, reject: mockReject };
  },
}));
jest.mock("@/lib/apiClient", () => ({
  apiClient: { skills: { checkCollisions: jest.fn() } },
}));

const draft: ExpertAgentDraft = {
  skillName: "IT",
  description: "IT requests",
  utterances: ["Reset password"],
  categoryId: "",
  owners: [],
  selectedCollectionId: "",
  selectedToolIds: [],
  systemInstruction: "Help",
};
const response = {
  description_checked: true,
  description_collisions: [],
  utterances_checked: true,
  utterance_collisions: [
    {
      utterance_text: "Reset password",
      matched_skill_id: "other",
      matched_skill_name: "Other",
      matched_utterance_text: "Reset my password",
      similarity: 0.9,
    },
  ],
};

function deferredCheck() {
  let resolve!: (data: typeof response) => void;
  let reject!: (error: Error) => void;
  const promise = new Promise<typeof response>((done, fail) => {
    resolve = done;
    reject = fail;
  });
  jest.mocked(apiClient.skills.checkCollisions).mockReturnValueOnce(promise);
  return { resolve, reject };
}

beforeEach(() => {
  jest.clearAllMocks();
  mockGuardActive = false;
});

it.each(["success", "failure"])(
  "cleans up warnings after %s and only notifies on success",
  async (outcome) => {
    const pending = deferredCheck();
    const add = jest.spyOn(window, "addEventListener");
    const remove = jest.spyOn(window, "removeEventListener");
    const { result } = renderHook(() => useCollisionCheck("skill"));
    act(() => {
      void result.current.check(draft);
      void result.current.check(draft);
    });
    expect(apiClient.skills.checkCollisions).toHaveBeenCalledTimes(1);
    expect(apiClient.skills.checkCollisions).toHaveBeenCalledWith({
      skill_id: "skill",
      skill_name: "IT",
      skill_description: "IT requests",
      utterances: ["Reset password"],
    });
    expect(result.current.isChecking).toBe(true);
    const listener = add.mock.calls.find(
      ([name]) => name === "beforeunload",
    )![1];
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(true);
    await act(async () => {
      if (outcome === "success") pending.resolve(response);
      else pending.reject(new Error("Offline"));
    });
    expect(result.current.isChecking).toBe(false);
    expect(result.current.hasChecked).toBe(outcome === "success");
    expect(Boolean(result.current.error)).toBe(outcome === "failure");
    expect(remove).toHaveBeenCalledWith("beforeunload", listener);
    const finishedUnload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(finishedUnload);
    expect(finishedUnload.defaultPrevented).toBe(false);
    expect(result.current.notification).toEqual(
      outcome === "success"
        ? {
            agentName: "IT",
            detailsUrl: `${window.location.pathname}?step=set-utterances`,
          }
        : null,
    );
    act(() => result.current.dismissNotification());
    expect(result.current.notification).toBeNull();
    add.mockRestore();
    remove.mockRestore();
  },
);

it("replaces prior results and clears errors on retry", async () => {
  const first = deferredCheck();
  const { result } = renderHook(() => useCollisionCheck("skill"));
  act(() => {
    void result.current.check(draft);
  });
  await act(async () => first.resolve(response));
  expect(result.current.matches["reset password"]).toHaveLength(1);
  const second = deferredCheck();
  act(() => {
    void result.current.check(draft);
  });
  expect(result.current.matches).toEqual({});
  await act(async () => second.reject(new Error("Failed")));
  expect(result.current.notification).toBeNull();
  expect(result.current.hasChecked).toBe(false);
  const third = deferredCheck();
  act(() => {
    void result.current.check(draft);
  });
  expect(result.current.error).toBeUndefined();
  await act(async () =>
    third.resolve({ ...response, utterance_collisions: [] }),
  );
  expect(result.current.matches["reset password"]).toEqual([]);
});

it.each(["unmount", "agent change", "leave"])(
  "ignores late responses after %s",
  async (action) => {
    const pending = deferredCheck();
    const { result, rerender, unmount } = renderHook(
      ({ id }) => useCollisionCheck(id),
      { initialProps: { id: "first" } },
    );
    act(() => {
      void result.current.check(draft);
    });
    if (action === "unmount") unmount();
    else if (action === "agent change") rerender({ id: "second" });
    else act(() => result.current.leave());
    await act(async () => pending.resolve(response));
    expect(result.current.notification).toBeNull();
    expect(result.current.hasChecked).toBe(false);
    const unload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(unload);
    expect(unload.defaultPrevented).toBe(false);
  },
);

it("allows step changes but guards departures and rejects an open dialog when finished", async () => {
  const pending = deferredCheck();
  const { result, rerender } = renderHook(() => useCollisionCheck("skill"));
  act(() => {
    void result.current.check(draft);
  });
  const enabled = mockGuard.mock.calls.at(-1)![0].enabled;
  expect(
    enabled({ to: `${window.location.pathname}?step=review`, type: "push" }),
  ).toBe(false);
  expect(enabled({ to: "/coworker-skills", type: "popstate" })).toBe(true);
  expect(enabled({ to: "/coworker-skills", type: "beforeunload" })).toBe(false);
  mockGuardActive = true;
  rerender();
  await act(async () => pending.resolve(response));
  expect(mockReject).toHaveBeenCalled();
});
