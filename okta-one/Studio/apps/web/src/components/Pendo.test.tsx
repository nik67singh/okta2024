jest.mock("@/providers/Auth", () => ({
  useAuthContext: jest.fn(),
}));

jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

import { render, waitFor } from "@testing-library/react";
import { Pendo } from "./Pendo";
import { PENDO_APP_ID, trackPendoEvent } from "@/lib/pendo";
import { useAuthContext } from "@/providers/Auth";
import { useCapabilityContext } from "@/providers/Capability";

const mockUseAuthContext = useAuthContext as jest.Mock;
const mockUseCapabilityContext = useCapabilityContext as jest.Mock;
const mockFetch = jest.fn();
global.fetch = mockFetch;

const signedIn = { user: { id: "00u123", email: "ada@okta.com" } };
const access = { effectiveRole: "owner", isReviewer: true };

const agentScript = () =>
  document.querySelector<HTMLScriptElement>("script[data-pendo-agent]");

beforeEach(() => {
  mockFetch.mockResolvedValue({
    ok: true,
    json: async () => ({ visitorId: "hashed-id" }),
  });
});

afterEach(() => {
  delete window.pendo;
  agentScript()?.remove();
  jest.clearAllMocks();
});

it("does not load Pendo before the user is signed in", () => {
  mockUseAuthContext.mockReturnValue({ user: null });
  mockUseCapabilityContext.mockReturnValue({ access: null });

  render(<Pendo />);

  expect(mockFetch).not.toHaveBeenCalled();
  expect(agentScript()).toBeNull();
});

it("waits for the role before initializing", async () => {
  mockUseAuthContext.mockReturnValue(signedIn);
  mockUseCapabilityContext.mockReturnValue({ access: null });

  render(<Pendo />);

  await waitFor(() => expect(mockFetch).toHaveBeenCalled());
  expect(window.pendo).toBeUndefined();
});

it("initializes with the hashed id and role, and no raw PII", async () => {
  mockUseAuthContext.mockReturnValue(signedIn);
  mockUseCapabilityContext.mockReturnValue({ access });

  render(<Pendo />);

  await waitFor(() => expect(window.pendo?._q).toHaveLength(1));
  expect(agentScript()?.src).toBe(
    `https://cdn.pendo.io/agent/static/${PENDO_APP_ID}/pendo.js`,
  );
  expect(window.pendo?._q?.[0]).toEqual([
    "initialize",
    { visitor: { id: "hashed-id", role: "owner", is_reviewer: true } },
  ]);
  expect(JSON.stringify(window.pendo?._q)).not.toMatch(/ada|00u123/);
});

it("re-identifies when the role changes, without loading the agent twice", async () => {
  mockUseAuthContext.mockReturnValue(signedIn);
  mockUseCapabilityContext.mockReturnValue({ access });

  const { rerender } = render(<Pendo />);
  await waitFor(() => expect(window.pendo?._q).toHaveLength(1));

  mockUseCapabilityContext.mockReturnValue({ access }); // same role: no new call
  rerender(<Pendo />);
  mockUseCapabilityContext.mockReturnValue({
    access: { effectiveRole: "any_user", isReviewer: false },
  });
  rerender(<Pendo />);

  await waitFor(() => expect(window.pendo?._q).toHaveLength(2));
  expect(window.pendo?._q?.[1]).toEqual([
    "identify",
    { visitor: { id: "hashed-id", role: "any_user", is_reviewer: false } },
  ]);
  expect(document.querySelectorAll("script[data-pendo-agent]")).toHaveLength(1);
});

it("adds the Okta profile attributes to the visitor", async () => {
  mockFetch.mockResolvedValue({
    ok: true,
    json: async () => ({
      visitorId: "hashed-id",
      profileAttributes: {
        department: "IT",
        location: "San Francisco",
        workerType: "Employee",
      },
    }),
  });
  mockUseAuthContext.mockReturnValue(signedIn);
  mockUseCapabilityContext.mockReturnValue({ access });

  render(<Pendo />);

  await waitFor(() => expect(window.pendo?._q).toHaveLength(1));
  expect(window.pendo?._q?.[0]).toEqual([
    "initialize",
    {
      visitor: {
        id: "hashed-id",
        role: "owner",
        is_reviewer: true,
        department: "IT",
        location: "San Francisco",
        workerType: "Employee",
      },
    },
  ]);
});

it("tags later track events with the identified visitor's metadata", async () => {
  mockFetch.mockResolvedValue({
    ok: true,
    json: async () => ({
      visitorId: "hashed-id",
      profileAttributes: { department: "IT" },
    }),
  });
  mockUseAuthContext.mockReturnValue(signedIn);
  mockUseCapabilityContext.mockReturnValue({ access });

  render(<Pendo />);
  await waitFor(() => expect(window.pendo?._q).toHaveLength(1));

  trackPendoEvent("coworker_skill_status_changed", { object_id: "skill-1" });

  expect(window.pendo?._q?.[1]).toEqual([
    "track",
    "coworker_skill_status_changed",
    {
      role: "owner",
      is_reviewer: true,
      department: "IT",
      object_id: "skill-1",
    },
  ]);
});

it("stays off when the identity route fails", async () => {
  mockFetch.mockResolvedValue({ ok: false, json: async () => ({}) });
  mockUseAuthContext.mockReturnValue(signedIn);
  mockUseCapabilityContext.mockReturnValue({ access });

  render(<Pendo />);

  await waitFor(() => expect(mockFetch).toHaveBeenCalled());
  expect(window.pendo).toBeUndefined();
});

describe("signing out", () => {
  // Stands in for the loaded pendo.js, which has the methods the snippet does not stub.
  const installAgent = () => {
    const agent = {
      initialize: jest.fn(),
      identify: jest.fn(),
      stopSendingEvents: jest.fn(),
      startSendingEvents: jest.fn(),
      clearSession: jest.fn(),
    };
    window.pendo = agent;
    return agent;
  };

  it("stops collection and clears the visitor, then resumes for the next sign-in", async () => {
    const agent = installAgent();
    mockUseAuthContext.mockReturnValue(signedIn);
    mockUseCapabilityContext.mockReturnValue({ access });

    const { rerender } = render(<Pendo />);
    await waitFor(() => expect(agent.initialize).toHaveBeenCalledTimes(1));

    mockUseAuthContext.mockReturnValue({ user: null });
    rerender(<Pendo />);

    expect(agent.stopSendingEvents).toHaveBeenCalledTimes(1);
    expect(agent.clearSession).toHaveBeenCalledTimes(1);

    mockUseAuthContext.mockReturnValue(signedIn);
    rerender(<Pendo />);

    await waitFor(() => expect(agent.identify).toHaveBeenCalledTimes(1));
    expect(agent.startSendingEvents).toHaveBeenCalledTimes(1);
    expect(agent.initialize).toHaveBeenCalledTimes(1);
  });

  it("stops collection on unmount", async () => {
    const agent = installAgent();
    mockUseAuthContext.mockReturnValue(signedIn);
    mockUseCapabilityContext.mockReturnValue({ access });

    const { unmount } = render(<Pendo />);
    await waitFor(() => expect(agent.initialize).toHaveBeenCalled());
    unmount();

    expect(agent.stopSendingEvents).toHaveBeenCalledTimes(1);
    expect(agent.clearSession).toHaveBeenCalledTimes(1);
  });

  it("drops a queued initialize if the user signs out before pendo.js loads", async () => {
    mockUseAuthContext.mockReturnValue(signedIn);
    mockUseCapabilityContext.mockReturnValue({ access });

    const { rerender } = render(<Pendo />);
    await waitFor(() => expect(window.pendo?._q).toHaveLength(1));

    mockUseAuthContext.mockReturnValue({ user: null });
    rerender(<Pendo />);
    expect(window.pendo?._q).toEqual([]);

    // Nothing was ever initialized, so the next sign-in must initialize, not identify.
    mockUseAuthContext.mockReturnValue(signedIn);
    rerender(<Pendo />);
    await waitFor(() => expect(window.pendo?._q).toHaveLength(1));
    expect(window.pendo?._q?.[0]?.[0]).toBe("initialize");
  });
});
