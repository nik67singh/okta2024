import { createRef } from "react";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { oktaOneApi } from "@/lib/oktaOneApi";
import {
  AUTO_CONNECT_ATTEMPTED_KEY,
  ConnectOktaResources,
  type ConnectOktaResourcesHandle,
} from ".";
import { navigateTo } from "./connect-url";

jest.mock("@/lib/oktaOneApi", () => ({
  oktaOneApi: { me: jest.fn() },
}));

jest.mock("./connect-url", () => ({
  ...jest.requireActual("./connect-url"),
  navigateTo: jest.fn(),
}));

// Resolve against the real en.json, so a copy key that was never added there
// fails the assertion instead of silently rendering the key.
jest.mock("@okta/odyssey-react-mui", () => ({
  odysseyTranslate: (key: string) => {
    const enTranslations = jest.requireActual("@/locales/en.json") as Record<
      string,
      string
    >;
    return enTranslations[key] ?? key;
  },
}));

const mockMe = oktaOneApi.me as jest.Mock;
const mockNavigateTo = navigateTo as jest.Mock;

const CONNECT = /Connect Okta One Coworker Skills/;
const FAILED = "Could not start the connection. Try again.";

function setLocation(pathAndQuery: string) {
  window.history.replaceState(null, "", pathAndQuery);
}

function connectTarget(): URL {
  return new URL(mockNavigateTo.mock.calls.at(-1)?.[0] as string, "http://x");
}

beforeEach(() => {
  jest.clearAllMocks();
  window.sessionStorage.clear();
  setLocation("/play?tab=chat");
  // Default: no okta-one session yet.
  mockMe.mockRejectedValue(new Error("428"));
});

it("does not show the connect action before the initial connection check settles", async () => {
  let resolveMe: (value: { user: { email: string } }) => void = () => {};
  mockMe.mockReturnValue(
    new Promise((resolve) => {
      resolveMe = resolve;
    }),
  );

  render(<ConnectOktaResources />);

  expect(
    screen.queryByRole("button", { name: CONNECT }),
  ).not.toBeInTheDocument();

  await act(async () => {
    resolveMe({ user: { email: "a@okta.com" } });
  });

  expect(await screen.findByRole("status")).toHaveTextContent(
    "Connected to Dex",
  );
  expect(
    screen.queryByRole("button", { name: CONNECT }),
  ).not.toBeInTheDocument();
});

it("redirects once, with no Okta prompt, back to the current page when okta-one reports no session", async () => {
  render(<ConnectOktaResources />);

  await waitFor(() => expect(mockNavigateTo).toHaveBeenCalledTimes(1));
  const target = connectTarget();
  expect(target.pathname).toBe("/api/okta-one/connect");
  expect(target.searchParams.get("return_to")).toBe("/play?tab=chat");
  expect(target.searchParams.get("prompt")).toBe("auto");
  expect(window.sessionStorage.getItem(AUTO_CONNECT_ATTEMPTED_KEY)).toBe("1");
  expect(screen.getByRole("button", { name: CONNECT })).toBeDisabled();
});

it("does not redirect automatically a second time in the same tab", async () => {
  window.sessionStorage.setItem(AUTO_CONNECT_ATTEMPTED_KEY, "1");

  render(<ConnectOktaResources />);

  expect(await screen.findByRole("button", { name: CONNECT })).toBeEnabled();
  expect(mockNavigateTo).not.toHaveBeenCalled();
});

it("does not redirect automatically when autoConnect is off", async () => {
  render(<ConnectOktaResources autoConnect={false} />);

  expect(await screen.findByRole("button", { name: CONNECT })).toBeEnabled();
  expect(mockNavigateTo).not.toHaveBeenCalled();
});

it("shows connected, with no button and no redirect, when okta-one already has a session", async () => {
  window.sessionStorage.setItem(AUTO_CONNECT_ATTEMPTED_KEY, "1");
  mockMe.mockResolvedValue({ user: { email: "a@okta.com" } });

  render(<ConnectOktaResources />);

  expect(await screen.findByRole("status")).toHaveTextContent(
    "Connected to Dex",
  );
  expect(
    screen.queryByRole("button", { name: CONNECT }),
  ).not.toBeInTheDocument();
  expect(mockNavigateTo).not.toHaveBeenCalled();
  // A working session re-arms the automatic attempt for a later expiry.
  expect(window.sessionStorage.getItem(AUTO_CONNECT_ATTEMPTED_KEY)).toBeNull();
});

it("hides the connected status when hideConnectedStatus is set", async () => {
  mockMe.mockResolvedValue({ user: { email: "a@okta.com" } });
  const onStatusChange = jest.fn();

  render(
    <ConnectOktaResources
      hideConnectedStatus
      onStatusChange={onStatusChange}
    />,
  );

  await waitFor(() =>
    expect(onStatusChange).toHaveBeenLastCalledWith("connected"),
  );
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: CONNECT }),
  ).not.toBeInTheDocument();
});

it("uses connectActionLabel for the connect action text", async () => {
  render(
    <ConnectOktaResources
      autoConnect={false}
      connectActionLabel="Connect to Dex"
    />,
  );

  expect(
    await screen.findByRole("button", { name: CONNECT }),
  ).toHaveTextContent("Connect to Dex");
});

it("consumes a connected result from the URL", async () => {
  setLocation("/play?tab=chat&okta_one=connected#top");
  mockMe.mockResolvedValue({ user: {} });

  render(<ConnectOktaResources />);

  expect(await screen.findByRole("status")).toBeInTheDocument();
  expect(`${window.location.pathname}${window.location.search}`).toBe(
    "/play?tab=chat",
  );
  expect(window.location.hash).toBe("#top");
});

it("after an error result, shows the failure and retries with Okta's sign-in page", async () => {
  setLocation("/play?okta_one=error&okta_one_reason=login_required");
  const user = userEvent.setup();

  render(<ConnectOktaResources />);

  expect(await screen.findByRole("alert")).toHaveTextContent(FAILED);
  expect(mockNavigateTo).not.toHaveBeenCalled();
  expect(window.location.search).toBe("");

  await user.click(screen.getByRole("button", { name: CONNECT }));

  const target = connectTarget();
  expect(target.searchParams.get("prompt")).toBe("login");
  expect(target.searchParams.get("return_to")).toBe("/play");
});

describe("where the agent login is not deployed", () => {
  const WEB_LOGIN = /Sign in to Okta One in a new tab/;
  const HINT = "Sign in to Okta One in the new tab, then come back here.";

  beforeEach(() => {
    setLocation("/play?okta_one=error&okta_one_reason=agent_login_unavailable");
  });

  it("offers the Okta One Web sign-in in a new tab instead of a failure", async () => {
    render(<ConnectOktaResources />);

    const link = await screen.findByRole("link", { name: WEB_LOGIN });
    expect(link).toHaveAttribute("href", "/api/okta-one/web-login");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: CONNECT }),
    ).not.toBeInTheDocument();
    expect(window.location.search).toBe("");
    expect(mockNavigateTo).not.toHaveBeenCalled();
  });

  it("connects when the user comes back after signing in to Okta One Web", async () => {
    const user = userEvent.setup();
    render(<ConnectOktaResources />);
    const link = await screen.findByRole("link", { name: WEB_LOGIN });
    // jsdom does not open tabs; stop the default navigation of this window.
    link.addEventListener("click", (event) => event.preventDefault());

    await user.click(link);
    expect(screen.getByRole("status")).toHaveTextContent(HINT);

    mockMe.mockResolvedValue({ user: { email: "a@okta.com" } });
    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Connected to Dex",
    );
    expect(
      screen.queryByRole("link", { name: WEB_LOGIN }),
    ).not.toBeInTheDocument();
  });

  it("keeps offering the sign-in while the user has not signed in yet", async () => {
    const user = userEvent.setup();
    render(<ConnectOktaResources />);
    const link = await screen.findByRole("link", { name: WEB_LOGIN });
    link.addEventListener("click", (event) => event.preventDefault());
    await user.click(link);

    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });

    expect(mockMe).toHaveBeenCalledTimes(2);
    expect(screen.getByRole("link", { name: WEB_LOGIN })).toBeInTheDocument();
  });

  it("does not check again on focus before the sign-in was opened", async () => {
    render(<ConnectOktaResources />);
    await screen.findByRole("link", { name: WEB_LOGIN });

    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });

    expect(mockMe).toHaveBeenCalledTimes(1);
  });
});

it("treats a failed Dex leg as disconnected even though okta-one has a session", async () => {
  // The flow sets the session cookie before the Dex leg, so /auth/me succeeds
  // while every chat or eval run would 401 for the missing Dex authorization.
  setLocation("/play?okta_one=error&okta_one_reason=dex_authorization_failed");
  mockMe.mockResolvedValue({
    user: { email: "a@okta.com" },
    agent_authorized: false,
  });
  const user = userEvent.setup();

  render(<ConnectOktaResources />);

  expect(await screen.findByRole("alert")).toHaveTextContent(FAILED);
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(mockNavigateTo).not.toHaveBeenCalled();
  expect(window.location.search).toBe("");

  await user.click(screen.getByRole("button", { name: CONNECT }));

  expect(connectTarget().searchParams.get("prompt")).toBe("login");
});

it("stays disconnected after a remount with no result in the URL when the Dex grant is missing", async () => {
  // The URL result is consumed on first mount; okta-one's agent_authorized is
  // what keeps the failure authoritative after a reload or navigating back.
  window.sessionStorage.setItem(AUTO_CONNECT_ATTEMPTED_KEY, "1");
  mockMe.mockResolvedValue({ user: {}, agent_authorized: false });

  const first = render(<ConnectOktaResources />);
  expect(
    await screen.findByRole("button", { name: CONNECT }),
  ).toBeInTheDocument();
  first.unmount();

  render(<ConnectOktaResources />);

  expect(
    await screen.findByRole("button", { name: CONNECT }),
  ).toBeInTheDocument();
  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(mockNavigateTo).not.toHaveBeenCalled();
});

it("redirects once on its own when the session has no Dex grant", async () => {
  mockMe.mockResolvedValue({ user: {}, agent_authorized: false });

  render(<ConnectOktaResources />);

  await waitFor(() => expect(mockNavigateTo).toHaveBeenCalledTimes(1));
  expect(connectTarget().searchParams.get("prompt")).toBe("auto");
});

it("treats an older okta-one without agent_authorized as connected", async () => {
  mockMe.mockResolvedValue({ user: {} });

  render(<ConnectOktaResources />);

  expect(await screen.findByRole("status")).toBeInTheDocument();
});

it("does not loop when the flow reports connected but no session reaches Studio", async () => {
  setLocation("/play?okta_one=connected");

  render(<ConnectOktaResources />);

  expect(await screen.findByRole("alert")).toHaveTextContent(FAILED);
  expect(mockNavigateTo).not.toHaveBeenCalled();
});

it("clicking the button lets Okta decide when nothing has failed yet", async () => {
  const user = userEvent.setup();
  render(<ConnectOktaResources autoConnect={false} />);

  await user.click(await screen.findByRole("button", { name: CONNECT }));

  expect(connectTarget().searchParams.get("prompt")).toBe("auto");
});

it("reports status changes to onStatusChange, including the initial unknown", async () => {
  const onStatusChange = jest.fn();
  render(
    <ConnectOktaResources
      autoConnect={false}
      onStatusChange={onStatusChange}
    />,
  );

  await waitFor(() =>
    expect(onStatusChange).toHaveBeenLastCalledWith("disconnected"),
  );
  expect(onStatusChange).toHaveBeenNthCalledWith(1, "unknown");
});

it("markDisconnected flips a connected status back and shows the button", async () => {
  mockMe.mockResolvedValue({ user: {} });
  const ref = createRef<ConnectOktaResourcesHandle>();
  render(<ConnectOktaResources ref={ref} />);
  await screen.findByRole("status");

  act(() => ref.current?.markDisconnected());

  expect(screen.getByRole("button", { name: CONNECT })).toBeEnabled();
  expect(mockNavigateTo).not.toHaveBeenCalled();
});

it("markDisconnected wins over a /auth/me check already in flight", async () => {
  let resolveMe: (value: unknown) => void = () => undefined;
  mockMe.mockReturnValue(
    new Promise((resolve) => {
      resolveMe = resolve;
    }),
  );
  const ref = createRef<ConnectOktaResourcesHandle>();
  render(<ConnectOktaResources ref={ref} />);

  act(() => ref.current?.markDisconnected());
  await act(async () => resolveMe({ user: {} }));

  expect(screen.queryByRole("status")).not.toBeInTheDocument();
  expect(screen.getByRole("button", { name: CONNECT })).toBeEnabled();
  expect(mockNavigateTo).not.toHaveBeenCalled();
});
