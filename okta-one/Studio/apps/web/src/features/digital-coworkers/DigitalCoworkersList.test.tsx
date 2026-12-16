import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import {
  useCreateDigitalCoworkerApiDigitalCoworkersPost,
  useListDigitalCoworkersApiDigitalCoworkersGet,
  useUpdateDigitalCoworkerApiDigitalCoworkersCoworkerIdPatch,
} from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";

import { DigitalCoworkersList } from "./DigitalCoworkersList";

jest.mock("@/lib/apiClient", () => ({
  useCreateDigitalCoworkerApiDigitalCoworkersPost: jest.fn(),
  useListDigitalCoworkersApiDigitalCoworkersGet: jest.fn(),
  useUpdateDigitalCoworkerApiDigitalCoworkersCoworkerIdPatch: jest.fn(),
}));
jest.mock("@/providers/Capability", () => ({
  useCapabilityContext: jest.fn(),
}));

const mockUseList = jest.mocked(useListDigitalCoworkersApiDigitalCoworkersGet);
const mockUseCapability = jest.mocked(useCapabilityContext);
const mockUseCreate = jest.mocked(
  useCreateDigitalCoworkerApiDigitalCoworkersPost,
);
const mockUseUpdate = jest.mocked(
  useUpdateDigitalCoworkerApiDigitalCoworkersCoworkerIdPatch,
);
const createMutate = jest.fn();
const updateMutate = jest.fn();

const coworkers = [
  {
    capabilities: ["Understands intent", "Shares context"],
    category_name: "Dex",
    created_at: "2026-10-19T00:00:00Z",
    display_name: "Dex",
    display_order: 0,
    has_logo: true,
    id: "dex-id",
    skill_count: 1,
    slug: "dex",
    status: "inactive" as const,
    subtitle: "Orchestrator for digital coworkers",
    updated_at: "2026-10-19T00:00:00Z",
  },
  {
    capabilities: ["Answers HR questions"],
    category_name: "People",
    created_at: "2026-10-19T00:00:00Z",
    display_name: "Poppy",
    display_order: 1,
    has_logo: false,
    id: "poppy-id",
    skill_count: 3,
    slug: "poppy",
    status: "pending" as const,
    subtitle: "Department: People Ops",
    updated_at: "2026-10-19T00:00:00Z",
  },
];

function mockQuery(overrides: Record<string, unknown> = {}) {
  mockUseList.mockReturnValue({
    data: { items: coworkers, total: coworkers.length },
    isError: false,
    isLoading: false,
    refetch: jest.fn(),
    ...overrides,
  } as never);
}

describe("DigitalCoworkersList", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockQuery();
    mockUseCapability.mockReturnValue({ isSuperAdmin: false } as never);
    mockUseCreate.mockReturnValue({
      isPending: false,
      mutateAsync: createMutate,
    } as never);
    mockUseUpdate.mockReturnValue({
      isPending: false,
      mutateAsync: updateMutate,
    } as never);
  });

  it("renders coworker cards with logos, metadata, and capabilities", () => {
    render(<DigitalCoworkersList />);

    expect(
      screen.getByRole("heading", { name: "Coworkers (2)" }),
    ).toBeVisible();
    expect(screen.getByText("Dex")).toBeVisible();
    expect(screen.getByRole("link", { name: "1 skill" })).toHaveAttribute(
      "href",
      "/coworker-skills?category=Dex&owner=all&status=active",
    );
    expect(
      screen.getByText("Orchestrator for digital coworkers"),
    ).toBeVisible();
    expect(screen.getByText("Understands intent")).toBeVisible();
    expect(document.querySelector("img")).toHaveAttribute(
      "src",
      "/api/studio/digital-coworkers/dex-id/logo",
    );
    expect(screen.getByText("Poppy")).toBeVisible();
    expect(screen.queryByText("Pending")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "3 skills" })).toHaveAttribute(
      "href",
      "/coworker-skills?category=Poppy&owner=all&status=active",
    );
    expect(screen.getByText("Department: People Ops")).toBeVisible();
    expect(screen.getByText("Understands intent").closest("ul")).toBeVisible();
  });

  it("renders loading cards", () => {
    mockQuery({ data: undefined, isLoading: true });
    render(<DigitalCoworkersList />);

    expect(screen.getByLabelText("Loading coworkers")).toBeInTheDocument();
  });

  it("renders the empty state without actions", () => {
    mockQuery({ data: { items: [], total: 0 } });
    render(<DigitalCoworkersList />);

    expect(screen.getByText("No coworkers yet")).toBeVisible();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("retries after an API error", () => {
    const refetch = jest.fn();
    mockQuery({ data: undefined, isError: true, refetch });
    render(<DigitalCoworkersList />);

    fireEvent.click(screen.getByText("Try again"));
    expect(refetch).toHaveBeenCalledTimes(1);
  });

  it("only shows admin actions to super admins", () => {
    const { rerender } = render(<DigitalCoworkersList />);
    expect(
      screen.queryByRole("button", { name: "Add digital coworker" }),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("Disabled")).not.toBeInTheDocument();
    expect(screen.queryByText("Pending")).not.toBeInTheDocument();

    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    rerender(<DigitalCoworkersList />);
    expect(
      screen.getByRole("button", { name: "Add digital coworker" }),
    ).toBeVisible();
    expect(screen.getByText("PENDING")).toBeVisible();
    expect(screen.getByText("DISABLED")).toBeVisible();
  });

  it("shows an active status beside the skill count for admins", () => {
    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    mockQuery({
      data: {
        items: [{ ...coworkers[0], status: "active" }],
        total: 1,
      },
    });

    render(<DigitalCoworkersList />);

    expect(screen.getByText("ACTIVE")).toBeVisible();
    expect(screen.getByRole("link", { name: "1 skill" })).toBeVisible();
  });

  it("opens the add drawer and updates the card preview", () => {
    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    render(<DigitalCoworkersList />);

    fireEvent.click(
      screen.getByRole("button", { name: "Add digital coworker" }),
    );
    expect(screen.getByText("Card preview")).toBeVisible();
    expect(
      screen.getByLabelText(
        "Sets the coworker name shown to users throughout Studio.",
      ),
    ).toBeVisible();
    expect(
      screen.getByLabelText(
        "Controls whether the coworker is active, pending, or disabled.",
      ),
    ).toBeVisible();
    expect(screen.getByPlaceholderText("e.g., Poppy")).toBeVisible();
    expect(screen.getByPlaceholderText("e.g., People")).toBeVisible();
    expect(screen.getByPlaceholderText("e.g., poppy")).toBeVisible();
    expect(
      screen.getByPlaceholderText("e.g., Department: People Ops"),
    ).toBeVisible();
    expect(screen.getByPlaceholderText("e.g., 1")).toBeVisible();
    fireEvent.change(screen.getByLabelText("Display name"), {
      target: { value: "Nova" },
    });
    expect(screen.getByText("Nova")).toBeVisible();
  });

  it("refetches the list once after creating a coworker", async () => {
    const refetch = jest.fn().mockResolvedValue(undefined);
    const createdCoworker = {
      ...coworkers[0],
      category_name: "Legal",
      display_name: "Lex",
      id: "lex-id",
      slug: "lex",
    };
    mockQuery({ refetch });
    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    createMutate.mockResolvedValue({ data: createdCoworker, status: 201 });
    render(<DigitalCoworkersList />);

    fireEvent.click(
      screen.getByRole("button", { name: "Add digital coworker" }),
    );
    fireEvent.change(screen.getByLabelText("Display name"), {
      target: { value: "Lex" },
    });
    fireEvent.change(screen.getByLabelText("Internal category name"), {
      target: { value: "Legal" },
    });
    fireEvent.change(screen.getByLabelText("Slug"), {
      target: { value: "lex" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(createMutate).toHaveBeenCalledTimes(1));
    await waitFor(() => expect(refetch).toHaveBeenCalledTimes(1));
  });

  it("sends the logo with metadata in one create request", async () => {
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: jest.fn().mockReturnValue("blob:nova-logo"),
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: jest.fn(),
    });
    const svg =
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" />';
    const logo = new File([svg], "nova.svg", { type: "image/svg+xml" });
    Object.defineProperty(logo, "text", {
      value: jest.fn().mockResolvedValue(svg),
    });
    const createdCoworker = {
      ...coworkers[0],
      category_name: "Operations",
      display_name: "Nova",
      id: "nova-id",
      slug: "nova",
    };
    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    createMutate.mockResolvedValue({ data: createdCoworker, status: 201 });
    render(<DigitalCoworkersList />);

    fireEvent.click(
      screen.getByRole("button", { name: "Add digital coworker" }),
    );
    fireEvent.change(screen.getByLabelText("Display name"), {
      target: { value: "Nova" },
    });
    fireEvent.change(screen.getByLabelText("Internal category name"), {
      target: { value: "Operations" },
    });
    fireEvent.change(screen.getByLabelText("Slug"), {
      target: { value: "nova" },
    });
    const logoInput =
      document.querySelector<HTMLInputElement>('input[type="file"]');
    expect(logoInput).not.toBeNull();
    fireEvent.change(logoInput!, {
      target: { files: [logo] },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(createMutate).toHaveBeenCalledWith({
        data: expect.objectContaining({ logo_svg: svg }),
      }),
    );
  });

  it("opens a saved coworker for editing and saves changes", async () => {
    const refetch = jest.fn().mockResolvedValue(undefined);
    mockQuery({ refetch });
    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    updateMutate.mockResolvedValue({ data: coworkers[0], status: 200 });
    render(<DigitalCoworkersList />);

    fireEvent.click(screen.getByText("Dex"));
    expect(screen.getByText("Edit digital coworker")).toBeVisible();
    expect(screen.getByLabelText("Internal category name")).toBeDisabled();
    fireEvent.change(screen.getByLabelText(/Subtitle/), {
      target: { value: "Updated subtitle" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() =>
      expect(updateMutate).toHaveBeenCalledWith(
        expect.objectContaining({
          coworkerId: "dex-id",
          data: expect.objectContaining({ subtitle: "Updated subtitle" }),
        }),
      ),
    );
    await waitFor(() => expect(refetch).toHaveBeenCalledTimes(1));
    expect(screen.getByText("Dex has been updated.")).toBeVisible();
  });

  it("blocks the page with a spinner while saving", async () => {
    let resolveUpdate: (value: unknown) => void = () => undefined;
    updateMutate.mockReturnValue(
      new Promise((resolve) => {
        resolveUpdate = resolve;
      }),
    );
    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    render(<DigitalCoworkersList />);

    fireEvent.click(screen.getByText("Dex"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(screen.getByRole("status", { name: "Saving..." })).toBeVisible();

    resolveUpdate({ data: coworkers[0], status: 200 });
    await waitFor(() =>
      expect(
        screen.queryByRole("status", { name: "Saving..." }),
      ).not.toBeInTheDocument(),
    );
  });

  it("scrolls to the error banner when saving fails", async () => {
    const scrollIntoView = jest.fn();
    const originalScrollIntoView = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = scrollIntoView;
    updateMutate.mockRejectedValue(new Error("Unable to update coworker"));
    mockUseCapability.mockReturnValue({ isSuperAdmin: true } as never);
    render(<DigitalCoworkersList />);

    fireEvent.click(screen.getByText("Dex"));
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Unable to update coworker",
    );
    expect(scrollIntoView).toHaveBeenCalledWith({
      behavior: "smooth",
      block: "start",
    });

    Element.prototype.scrollIntoView = originalScrollIntoView;
  });
});
