import { type ReactNode } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { apiClient, type SkillResponse } from "@/lib/apiClient";
import {
  ExpertAgentCollectionFields,
  ExpertAgentDescription,
  ExpertAgentNameList,
  ExpertAgentOwners,
} from "./ExpertAgentMetadata";

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    collections: { useList: jest.fn(), getSourceIds: jest.fn() },
    rag: { useGetCollection: jest.fn(), useListDataSources: jest.fn() },
  },
}));
const kendra = jest.mocked(apiClient.collections.useList);
const udp = jest.mocked(apiClient.rag.useGetCollection);
const udpSources = jest.mocked(apiClient.rag.useListDataSources);
const skill: SkillResponse = {
  skill_id: "agent",
  skill_name: "Support",
  skill_description: "Support requests",
  created_at: "2026-09-17",
  updated_at: "2026-09-18",
};
let root: HTMLDivElement;
const refetch = jest.fn();
beforeEach(() => {
  global.ResizeObserver = jest.fn(() => ({
    observe: jest.fn(),
    disconnect: jest.fn(),
    unobserve: jest.fn(),
  }));
  jest.clearAllMocks();
  root = document.createElement("div");
  document.body.append(root);
  kendra.mockReturnValue({ data: [], refetch } as unknown as ReturnType<
    typeof kendra
  >);
  udp.mockReturnValue({ refetch } as unknown as ReturnType<typeof udp>);
  udpSources.mockReturnValue({} as ReturnType<typeof udpSources>);
});
afterEach(() => {
  cleanup();
  root.remove();
  jest.restoreAllMocks();
});
function show(children: ReactNode) {
  return render(
    <OdysseyProvider emotionRootElement={root}>{children}</OdysseyProvider>,
  );
}

it("fetches neither collection type without a binding and shows no tools or sources", () => {
  show(<ExpertAgentCollectionFields skill={skill} />);
  expect(kendra).toHaveBeenCalledWith(
    expect.objectContaining({ enabled: false }),
  );
  expect(udp).toHaveBeenCalledWith(
    { collectionId: "" },
    expect.objectContaining({ enabled: false }),
  );
  expect(udpSources).toHaveBeenCalledWith(
    expect.anything(),
    expect.objectContaining({ enabled: false }),
  );
  expect(screen.queryByRole("link")).not.toBeInTheDocument();
  expect(screen.getAllByText("None")).toHaveLength(2);
});

it.each([undefined, "Kendra"])(
  "uses the Kendra list for source %s and lists distinct source and tool names",
  (source) => {
    kendra.mockReturnValue({
      data: [
        {
          id: "bound",
          name: "Knowledge",
          details: [
            { id: "one", datasource_name: "Confluence" },
            { id: "one", datasource_name: "Confluence" },
            { id: "two", datasource_type: "S3" },
          ],
        },
      ],
      refetch,
    } as unknown as ReturnType<typeof kendra>);
    jest
      .mocked(apiClient.collections.getSourceIds)
      .mockReturnValue(["one", "one", "two"]);
    show(
      <ExpertAgentCollectionFields
        skill={{
          ...skill,
          collection_id: "bound",
          collection_source: source,
          tools: [
            { tool_id: "a", tool_name: "jira-search" },
            { tool_id: "a", tool_name: "jira-search" },
            { tool_id: "b" },
          ],
        }}
      />,
    );
    expect(screen.getByText("Knowledge")).toBeVisible();
    expect(kendra).toHaveBeenCalledWith(
      expect.objectContaining({ enabled: true }),
    );
    expect(udp).toHaveBeenCalledWith(
      { collectionId: "bound" },
      expect.objectContaining({ enabled: false }),
    );
    expect(screen.getByText("jira-search, b")).toBeVisible();
    expect(screen.getByText("Confluence, S3")).toBeVisible();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  },
);

it("uses the UDP collection name and names its distinct sources", () => {
  udp.mockReturnValue({
    data: {
      id: "bound",
      name: "UDP knowledge",
      data_source_ids: ["a", "b", "a"],
    },
    refetch,
  } as unknown as ReturnType<typeof udp>);
  udpSources.mockReturnValue({
    data: [{ id: "a", name: "Handbook" }],
  } as unknown as ReturnType<typeof udpSources>);
  show(
    <ExpertAgentCollectionFields
      skill={{ ...skill, collection_id: "bound", collection_source: "UDP" }}
    />,
  );
  expect(screen.getByText("UDP knowledge")).toBeVisible();
  expect(udpSources).toHaveBeenCalledWith(
    { collection_id: "bound", limit: 500 },
    expect.objectContaining({ enabled: true }),
  );
  // An id the list didn't return still shows, by id.
  expect(screen.getByText("Handbook, b")).toBeVisible();
  expect(kendra).toHaveBeenCalledWith(
    expect.objectContaining({ enabled: false }),
  );
});

it("announces local loading without showing false sources or hiding tools", () => {
  udp.mockReturnValue({ isLoading: true } as ReturnType<typeof udp>);
  show(
    <ExpertAgentCollectionFields
      skill={{
        ...skill,
        collection_id: "bound",
        collection_source: "UDP",
        tools: [{ tool_id: "tool", tool_name: "search" }],
      }}
    />,
  );
  const [collectionStatus, sourcesStatus] = screen.getAllByRole("status");
  expect(collectionStatus).toHaveTextContent("Loading collection details...");
  expect(sourcesStatus).toHaveTextContent("Loading data sources...");
  expect(
    screen
      .getAllByRole("progressbar")
      .map((bar) => bar.getAttribute("aria-label")),
  ).toEqual(["Loading collection details...", "Loading data sources..."]);
  expect(screen.queryByText("None")).not.toBeInTheDocument();
  expect(screen.getByText("search")).toBeVisible();
});

it("shows the shared loader rather than raw ids while the UDP source names are loading", () => {
  udp.mockReturnValue({
    data: { id: "bound", name: "UDP knowledge", data_source_ids: ["a"] },
    refetch,
  } as unknown as ReturnType<typeof udp>);
  udpSources.mockReturnValue({ isLoading: true } as ReturnType<
    typeof udpSources
  >);
  show(
    <ExpertAgentCollectionFields
      skill={{ ...skill, collection_id: "bound", collection_source: "UDP" }}
    />,
  );
  expect(screen.getByText("UDP knowledge")).toBeVisible();
  expect(screen.getByRole("status")).toHaveTextContent(
    "Loading data sources...",
  );
  expect(screen.getByRole("progressbar")).toHaveAccessibleName(
    "Loading data sources...",
  );
  expect(screen.queryByText("a")).not.toBeInTheDocument();
});

it.each(["failed", "missing", "malformed", "null-detail"])(
  "keeps %s lookups local and offers Retry instead of no sources",
  (failure) => {
    const data = {
      malformed: [{ id: "bound", name: "Knowledge" }],
      "null-detail": [{ id: "bound", name: "Knowledge", details: [null] }],
    }[failure];
    kendra.mockReturnValue({
      data: data ?? [],
      isError: failure === "failed",
      refetch,
    } as unknown as ReturnType<typeof kendra>);
    jest.mocked(apiClient.collections.getSourceIds).mockReturnValue(undefined);
    show(
      <ExpertAgentCollectionFields
        skill={{
          ...skill,
          collection_id: "bound",
          tools: [{ tool_id: "tool", tool_name: "search" }],
        }}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Unable to load collection details",
    );
    fireEvent.click(screen.getByRole("link", { name: "Retry" }));
    expect(refetch).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("None")).not.toBeInTheDocument();
    expect(screen.getByText("search")).toBeVisible();
  },
);

it("only offers description expansion on overflow and associates its control", () => {
  const scroll = jest
    .spyOn(HTMLElement.prototype, "scrollHeight", "get")
    .mockReturnValue(80);
  jest.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(42);
  show(<ExpertAgentDescription value="Long description" />);
  const toggle = screen.getByRole("button", { name: "View more" });
  expect(
    document.getElementById(toggle.getAttribute("aria-controls")!),
  ).toHaveTextContent("Long description");
  fireEvent.click(toggle);
  expect(screen.getByRole("button", { name: "Show less" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );
  fireEvent.click(screen.getByRole("button", { name: "Show less" }));
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  cleanup();
  scroll.mockReturnValue(42);
  show(<ExpertAgentDescription value="Short description" />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("shows the first owner and a separate count with all names in the tooltip", async () => {
  show(
    <ExpertAgentOwners
      skill={{
        ...skill,
        owners: [
          {
            user_id: "1",
            display_name: "First Owner",
            email: "one@okta.com",
            status: "active",
          },
          {
            user_id: "2",
            display_name: "Second Owner",
            email: "two@okta.com",
            status: "active",
          },
        ],
      }}
    />,
  );
  expect(screen.getByText("First Owner")).toBeVisible();
  expect(screen.getByText("+1")).toBeVisible();
  fireEvent.mouseOver(screen.getByText("First Owner"));
  expect(await screen.findByRole("tooltip")).toHaveTextContent(
    "First Owner, Second Owner",
  );
});

it("shows at most three names and the rest behind a +N tooltip", async () => {
  show(<ExpertAgentNameList names={["one", "two", "three", "four", "five"]} />);
  expect(screen.getByText("one, two, three")).toBeVisible();
  fireEvent.mouseOver(screen.getByText("+2"));
  expect(await screen.findByRole("tooltip")).toHaveTextContent("four, five");
});

it("shows up to three names without a +N", () => {
  show(<ExpertAgentNameList names={["one", "two", "three"]} />);
  expect(screen.getByText("one, two, three")).toBeVisible();
  expect(screen.queryByText(/^\+/)).not.toBeInTheDocument();
});
