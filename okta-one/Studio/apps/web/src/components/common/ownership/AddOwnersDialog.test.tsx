import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { apiClient, type OktaUserSearchResponse } from "@/lib/apiClient";
import {
  ownerFromEmail,
  toOwnershipPayload,
} from "@/features/skills/components/ownership-section";
import { AddOwnersDialog } from "./AddOwnersDialog";
import { createExpertAgentNewTranslations } from "@/features/skills/components/create-expert-agent-new/translations";

const copy = createExpertAgentNewTranslations.ownership;

jest.mock("@langchain/langgraph-sdk", () => ({ Client: jest.fn() }));

const victoria = { fullName: "Victoria Garcia", email: "victoria@okta.com" };
const alex = { fullName: "Alex Chen", email: "alex@okta.com" };
const owners = [ownerFromEmail("primary@okta.com", { isCreator: true })];
const search = jest.spyOn(apiClient.users, "search");

function setup() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  const add = jest.fn();
  const close = jest.fn();
  const view = render(
    <QueryClientProvider client={client}>
      <OdysseyProvider>
        <AddOwnersDialog
          copy={copy}
          owners={owners}
          onAdd={add}
          onClose={close}
        />
      </OdysseyProvider>
    </QueryClientProvider>,
  );
  return {
    ...view,
    add,
    close,
    user: userEvent.setup({ advanceTimers: jest.advanceTimersByTime }),
    input: screen.getByRole("combobox", { name: "Search users" }),
  };
}

async function debounce() {
  await act(async () => {
    jest.advanceTimersByTime(300);
  });
}

beforeEach(() => {
  jest.useFakeTimers();
  search.mockReset().mockResolvedValue({ users: [victoria, alex] });
});
afterEach(() => {
  cleanup();
  jest.clearAllTimers();
  jest.useRealTimers();
});

it("focuses the combobox, requires two characters and debounces requests", async () => {
  const { user, input } = setup();
  expect(input).toHaveFocus();
  expect(screen.getByRole("button", { name: "Add co-owners" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  await user.type(input, "v");
  await debounce();
  expect(search).not.toHaveBeenCalled();
  await user.type(input, "ic");
  await act(async () => {
    jest.advanceTimersByTime(299);
  });
  expect(search).not.toHaveBeenCalled();
  await act(async () => {
    jest.advanceTimersByTime(1);
  });
  expect(search).toHaveBeenCalledTimes(1);
  expect(search).toHaveBeenCalledWith(
    { q: "vic", limit: 20 },
    expect.any(AbortSignal),
  );
  expect(
    await screen.findByRole("option", {
      name: "Victoria Garcia (victoria@okta.com)",
    }),
  ).toBeInTheDocument();
});

it("preserves multi-selections across searches and submits only selected directory users", async () => {
  const { user, input, add } = setup();
  search
    .mockResolvedValueOnce({ users: [victoria] })
    .mockResolvedValueOnce({ users: [alex] });
  await user.type(input, "vic");
  await debounce();
  await screen.findByRole("option", { name: /Victoria Garcia/ });
  await user.keyboard("{Home}{Enter}");
  expect(input).toHaveFocus();
  expect(input).toHaveAttribute("aria-expanded", "false");
  expect(
    screen.queryByText("Enter at least 2 characters."),
  ).not.toBeInTheDocument();
  await user.keyboard("alex");
  await debounce();
  await screen.findByRole("option", { name: /Alex Chen/ });
  await user.keyboard("{Home}{Enter}");
  expect(input).toHaveFocus();
  await user.click(screen.getByRole("button", { name: "Add co-owners" }));
  expect(add).toHaveBeenCalledWith([
    { ...ownerFromEmail(victoria.email), name: victoria.fullName },
    { ...ownerFromEmail(alex.email), name: alex.fullName },
  ]);
  expect(toOwnershipPayload(add.mock.calls[0][0])).toEqual([
    victoria.email,
    alex.email,
  ]);
});

it("filters invalid and duplicate emails but keeps existing and selected users disabled", async () => {
  search.mockResolvedValue({
    users: [
      { email: " PRIMARY@OKTA.COM " },
      victoria,
      { ...victoria, email: " VICTORIA@OKTA.COM " },
      { email: null },
      { email: "external@example.com" },
      { email: "fallback@okta.com", fullName: null },
    ],
  });
  const { user, input, add } = setup();
  await user.type(input, "login");
  await debounce();
  expect(await screen.findAllByRole("option")).toHaveLength(3);
  const primary = screen.getByRole("option", { name: "primary@okta.com" });
  expect(primary).toHaveAttribute("aria-disabled", "true");
  fireEvent.click(primary);
  expect(screen.getByRole("button", { name: "Add co-owners" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  await user.click(input);
  expect(
    screen.getByRole("option", { name: "fallback@okta.com" }),
  ).toBeInTheDocument();
  await user.keyboard("{Home}{Enter}");
  await user.type(input, "vic");
  await debounce();
  const selected = await screen.findByRole("option", {
    name: /Victoria Garcia/,
  });
  expect(selected).toHaveAttribute("aria-disabled", "true");
  await expect(user.click(selected)).rejects.toThrow("pointer-events: none");
  await user.click(screen.getByRole("button", { name: "Add co-owners" }));
  expect(add).toHaveBeenLastCalledWith([
    { ...ownerFromEmail(victoria.email), name: victoria.fullName },
  ]);
  fireEvent.keyUp(
    screen.getByRole("button", { name: "Victoria Garcia (victoria@okta.com)" }),
    { key: "Backspace" },
  );
  await user.type(input, "vic");
  await debounce();
  expect(
    await screen.findByRole("option", { name: /Victoria Garcia/ }),
  ).toHaveAttribute("aria-disabled", "false");
});

it("does not add arbitrary typed email addresses", async () => {
  search.mockResolvedValue({ users: [] });
  const { user, input, add } = setup();
  await user.type(input, "unknown@okta.com");
  await debounce();
  await screen.findByText("No matching users available to add.");
  await user.keyboard("{Enter}");
  fireEvent.click(screen.getByRole("button", { name: "Add co-owners" }));
  expect(add).not.toHaveBeenCalled();
});

it("shows failures with Retry and retains selected users", async () => {
  const { user, input } = setup();
  await user.type(input, "vic");
  await debounce();
  await user.click(
    await screen.findByRole("option", { name: /Victoria Garcia/ }),
  );
  search.mockRejectedValueOnce(new Error("Offline"));
  await user.type(input, "alex");
  await debounce();
  const error = await screen.findByRole("alert");
  expect(error).toHaveTextContent("Unable to search users");
  expect(input).toHaveAttribute("aria-invalid", "false");
  expect(input).toHaveAccessibleDescription(/Unable to search users/);
  expect(
    screen.getByText("Victoria Garcia (victoria@okta.com)"),
  ).toBeInTheDocument();
  search.mockResolvedValue({ users: [alex] });
  await user.click(within(error).getByRole("link", { name: "Retry" }));
  await waitFor(() =>
    expect(screen.queryByRole("alert")).not.toBeInTheDocument(),
  );
  await user.click(input);
  expect(
    await screen.findByRole("option", { name: /Alex Chen/ }),
  ).toBeInTheDocument();
});

it("cancels superseded and unmounted searches and ignores late results", async () => {
  let resolveFirst!: (value: OktaUserSearchResponse) => void;
  const signals: AbortSignal[] = [];
  search.mockImplementation((_params, signal) => {
    signals.push(signal!);
    return signals.length === 1
      ? new Promise((resolve) => {
          resolveFirst = resolve;
        })
      : Promise.resolve({ users: [alex] });
  });
  const { input, unmount } = setup();
  const status = screen.getByRole("status");
  expect(status).toBeEmptyDOMElement();
  expect(status).toHaveAttribute("aria-live", "polite");
  expect(status).toHaveAttribute("aria-atomic", "true");
  fireEvent.change(input, { target: { value: "vic" } });
  await debounce();
  expect(screen.getAllByRole("status")).toHaveLength(1);
  expect(status).toHaveTextContent("Searching users...");
  expect(screen.queryByText(/Loading/)).not.toBeInTheDocument();
  expect(
    screen
      .getAllByText("Searching users...")
      .find((node) => node.getAttribute("aria-hidden") === "true"),
  ).toBeInTheDocument();
  fireEvent.change(input, { target: { value: "" } });
  expect(status).toBeEmptyDOMElement();
  expect(signals[0].aborted).toBe(true);
  fireEvent.change(input, { target: { value: "alex" } });
  await debounce();
  await screen.findByRole("option", { name: /Alex Chen/ });
  expect(status).toBeEmptyDOMElement();
  await act(async () => resolveFirst({ users: [victoria] }));
  expect(
    screen.queryByRole("option", { name: /Victoria Garcia/ }),
  ).not.toBeInTheDocument();
  search.mockImplementation((_params, signal) => {
    signals.push(signal!);
    return new Promise(() => undefined);
  });
  fireEvent.change(input, { target: { value: "pending" } });
  await debounce();
  unmount();
  expect(signals.at(-1)!.aborted).toBe(true);
});
