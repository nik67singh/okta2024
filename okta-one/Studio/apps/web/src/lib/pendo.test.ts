import { act, renderHook } from "@testing-library/react";
import {
  setPendoVisitorMetadata,
  stopPendo,
  trackPendoEvent,
  usePendoActive,
} from "./pendo";

const track = jest.fn();

beforeEach(() => {
  window.pendo = { track };
});

afterEach(() => {
  setPendoVisitorMetadata(null);
  delete window.pendo;
  jest.clearAllMocks();
});

describe("trackPendoEvent", () => {
  it("copies the visitor's current metadata onto the event", () => {
    setPendoVisitorMetadata({
      role: "owner",
      is_reviewer: true,
      department: "IT",
      location: "San Francisco",
      workerType: "Employee",
    });

    trackPendoEvent("coworker_skill_status_changed", { object_id: "skill-1" });

    expect(track).toHaveBeenCalledWith("coworker_skill_status_changed", {
      role: "owner",
      is_reviewer: true,
      department: "IT",
      location: "San Francisco",
      workerType: "Employee",
      object_id: "skill-1",
    });
  });

  it("records the metadata as it was when each event fired", () => {
    setPendoVisitorMetadata({ role: "any_user", is_reviewer: false });
    trackPendoEvent("first", {});
    setPendoVisitorMetadata({ role: "owner", is_reviewer: false });
    trackPendoEvent("second", {});

    expect(track.mock.calls).toEqual([
      ["first", { role: "any_user", is_reviewer: false }],
      ["second", { role: "owner", is_reviewer: false }],
    ]);
  });

  it("lets an event's own property win over a metadata field of the same name", () => {
    setPendoVisitorMetadata({ role: "owner" });

    trackPendoEvent("event", { role: "event-role" });

    expect(track).toHaveBeenCalledWith("event", { role: "event-role" });
  });

  it("drops the metadata once Pendo is stopped", () => {
    setPendoVisitorMetadata({ role: "owner" });
    stopPendo();
    window.pendo = { track };

    trackPendoEvent("event", { object_id: "skill-1" });

    expect(track).toHaveBeenCalledWith("event", { object_id: "skill-1" });
  });

  it("is a no-op before the agent is loaded", () => {
    delete window.pendo;

    expect(() => trackPendoEvent("event", {})).not.toThrow();
  });
});

describe("usePendoActive", () => {
  it("is on only between identifying the visitor and stopping", () => {
    const { result } = renderHook(() => usePendoActive());
    expect(result.current).toBe(false);

    act(() => setPendoVisitorMetadata({ role: "owner" }));
    expect(result.current).toBe(true);

    act(() => {
      stopPendo();
    });
    expect(result.current).toBe(false);
  });
});
