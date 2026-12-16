import React from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ListingPageTemplate } from "@/components/common/listing";
import { apiClient, type ToolResponse } from "@/lib/apiClient";
import { TOOL_STATUS_VALUES } from "@/types/studio-status";
import { ToolsDashboard } from ".";
import { toolsDashboardStyles } from "./styles";

jest.mock("@mui/material/Tooltip", () => ({
  __esModule: true,
  default: function MockMuiTooltip({ children, title }: any) {
    const React = jest.requireActual("react");
    const [isOpen, setIsOpen] = React.useState(false);
    const child = React.Children.only(children);

    return React.cloneElement(child, {
      onMouseEnter: (event: React.MouseEvent) => {
        child.props.onMouseEnter?.(event);
        setIsOpen(true);
      },
      onMouseLeave: (event: React.MouseEvent) => {
        child.props.onMouseLeave?.(event);
        setIsOpen(false);
      },
      children: (
        <>
          {child.props.children}
          {isOpen ? <span role="tooltip">{title}</span> : null}
        </>
      ),
    });
  },
}));

jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    tools: {
      useHealthcheck: jest.fn(),
      useList: jest.fn(),
    },
  },
}));

jest.mock("@okta/odyssey-react-mui/icons", () => ({
  MoreIcon: () => <span aria-hidden="true" />,
}));

jest.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children, component: Component = "div", sx: _sx, ...props }: any) => (
    <Component {...props}>{children}</Component>
  ),
  Button: ({ label, onClick }: any) => (
    <button onClick={onClick}>{label}</button>
  ),
  Dialog: ({ children, isOpen, primaryCallToActionComponent, title }: any) =>
    isOpen ? (
      <div role="dialog">
        <h2>{title}</h2>
        {children}
        {primaryCallToActionComponent}
      </div>
    ) : null,
  Link: ({ children, href, onClick, rel, target }: any) => (
    <a
      href={href}
      onClick={onClick}
      rel={rel}
      target={target}
    >
      {children}
    </a>
  ),
  MenuButton: ({ children, ariaLabel }: any) => (
    <div aria-label={ariaLabel}>{children}</div>
  ),
  MenuItem: ({ children, isDisabled, onClick }: any) => (
    <button
      disabled={isDisabled}
      onClick={onClick}
    >
      {children}
    </button>
  ),
  Paragraph: ({ children }: any) => <p>{children}</p>,
  Status: ({ label }: any) => <span>{label}</span>,
  Support: ({ children }: any) => <span>{children}</span>,
  Tag: ({ label }: any) => <span>{label}</span>,
}));

jest.mock("@/components/common/details-drawer", () => ({
  ResourceDetailsDrawer: jest.fn(
    ({ isOpen, renderDetails, source, title }: any) =>
      isOpen ? (
        <aside role="dialog">
          <h2>
            {typeof title === "function" ? title({ data: source.data }) : title}
          </h2>
          {source.data
            ? renderDetails(source.data, { data: source.data })
            : null}
        </aside>
      ) : null,
  ),
}));

jest.mock("@/components/common/listing", () => ({
  PlainTextTooltip: function MockPlainTextTooltip({ children, text }: any) {
    const [isOpen, setIsOpen] = React.useState(false);

    return (
      <div
        onMouseEnter={() => setIsOpen(true)}
        onMouseLeave={() => setIsOpen(false)}
      >
        {children}
        {isOpen ? <span role="tooltip">{text}</span> : null}
      </div>
    );
  },
  ListingPageTemplate: jest.fn((props) => {
    const result = props.source.useList(props.source.options);
    const rows = result.data ? props.source.selectRows(result.data) : [];

    return (
      <section data-testid="listing-template">
        <h1>{props.title}</h1>
        <p>{props.description}</p>
        <button onClick={props.primaryAction.onClick}>
          {props.primaryAction.label}
        </button>
        {rows.map((row: any) => (
          <article
            data-testid={`row-${row.id}`}
            key={row.id}
          >
            {props.columns.map((column: any) => (
              <div key={column.id}>
                {column.renderCell
                  ? column.renderCell(row)
                  : String(column.accessor?.(row) ?? "")}
              </div>
            ))}
          </article>
        ))}
      </section>
    );
  }),
}));

const mockUseHealthcheck = apiClient.tools.useHealthcheck as jest.Mock;
const mockUseList = apiClient.tools.useList as jest.Mock;
const mockListingPageTemplate = ListingPageTemplate as jest.Mock;

const tools: ToolResponse[] = [
  {
    id: "tool-1",
    lastModifiedDate: "2026-06-28T10:30:00Z",
    authMethod: "m2m_auth0",
    lastModifiedUser: "Sandeep Deolkar",
    mcpServerName: "Kendra MCP",
    mcpUrl: "https://mcp.example.com/mcp",
    name: "kendra",
    status: "active",
    toolCount: 10,
    toolNames: ["search", "answer"],
  },
  {
    id: "tool-2",
    lastModifiedDate: "2026-06-28T10:30:00Z",
    lastModifiedUser: "Sandeep Deolkar",
    name: "servicenow",
    status: "pending",
    toolNames: ["create_ticket", "get_ticket"],
  },
];

describe("ToolsDashboard", () => {
  beforeEach(() => {
    jest.clearAllMocks();
    mockUseHealthcheck.mockReturnValue({
      data: { healthy: true },
      isError: false,
      isFetching: false,
      isLoading: false,
      refetch: jest.fn(),
    });
    mockUseList.mockReturnValue({
      data: tools,
      isLoading: false,
      refetch: jest.fn(),
    });
  });

  it("configures ListingPageTemplate for MCP servers", () => {
    render(<ToolsDashboard />);

    expect(
      screen.getByRole("heading", { name: "MCP Servers" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Manage Model Context Protocol tool servers"),
    ).toBeInTheDocument();
    expect(mockListingPageTemplate).toHaveBeenCalledWith(
      expect.objectContaining({
        density: "comfortable",
        isFullWidth: true,
        primaryAction: expect.objectContaining({ label: "Register tool" }),
        title: "MCP Servers",
      }),
      undefined,
    );
  });

  it("uses the supported tools listing columns only", () => {
    render(<ToolsDashboard />);

    const props = mockListingPageTemplate.mock.calls[0][0];

    expect(props.columns.map((column: any) => column.id)).toEqual([
      "name",
      "status",
      "tools",
      "owner",
      "updatedAt",
      "actions",
    ]);
    expect(props.columns.map((column: any) => column.header)).toEqual([
      "Server name",
      "Status",
      "Tools",
      "Owner",
      "Last updated",
      "",
    ]);
  });

  it("uses sentence-case sort labels without changing visible headings", () => {
    render(<ToolsDashboard />);

    const { columns } = mockListingPageTemplate.mock.calls[0][0];
    expect(
      columns.map((column: { header: string; sortLabel?: string }) => [
        column.header,
        column.sortLabel,
      ]),
    ).toEqual([
      ["Server name", "server name"],
      ["Status", "status"],
      ["Tools", "tools"],
      ["Owner", "owner"],
      ["Last updated", "last updated"],
      ["", undefined],
    ]);
  });

  it("maps generated ToolResponse rows from the apiClient", () => {
    render(<ToolsDashboard />);

    const props = mockListingPageTemplate.mock.calls[0][0];
    const rows = props.source.selectRows(tools);

    expect(mockUseList).toHaveBeenCalled();
    expect(rows).toEqual([
      expect.objectContaining({
        id: "tool-1",
        name: "Kendra MCP",
        owner: "Sandeep Deolkar",
        status: "active",
        toolsCount: 10,
      }),
      expect.objectContaining({
        id: "tool-2",
        name: "servicenow",
        status: "pending",
        toolsCount: 2,
      }),
    ]);
  });

  describe("grouping tools under their servers (BTGAI-3650)", () => {
    const serverTools: ToolResponse[] = [
      {
        id: "sn-1",
        lastModifiedDate: "2026-06-01T10:00:00Z",
        lastModifiedUser: "Older Owner",
        mcpServerName: "servicenow",
        mcpUrl: "https://mcp.example.com/servicenow",
        name: "servicenow",
        status: "active",
        toolCount: 1,
        toolNames: ["look_user_by_email"],
      },
      {
        id: "sn-2",
        lastModifiedDate: "2026-06-28T10:00:00Z",
        lastModifiedUser: "Newer Owner",
        mcpServerName: "servicenow",
        mcpUrl: "https://mcp.example.com/servicenow",
        name: "servicenow",
        status: "pending",
        toolCount: 1,
        toolNames: ["create_incident"],
      },
      {
        id: "other",
        mcpServerName: "servicenow",
        mcpUrl: "https://mcp.example.com/other",
        name: "servicenow",
        status: "active",
        toolCount: 1,
        toolNames: ["unrelated"],
      },
    ];

    function rowsFor(data: ToolResponse[]) {
      render(<ToolsDashboard />);
      return mockListingPageTemplate.mock.calls[0][0].source.selectRows(data);
    }

    it("shows one row per server, with every tool counted under it", () => {
      const rows = rowsFor(serverTools);

      expect(rows).toHaveLength(2);
      expect(rows[0]).toEqual(
        expect.objectContaining({
          name: "servicenow",
          toolNames: ["create_incident", "look_user_by_email"],
          toolsCount: 2,
        }),
      );
    });

    it("takes owner and date from the most recently updated tool", () => {
      const [server] = rowsFor(serverTools);

      expect(server.owner).toBe("Newer Owner");
      expect(server.updatedAt).toBe("2026-06-28T10:00:00Z");
    });

    it("reports a server as not active when any of its tools is not", () => {
      const [server] = rowsFor(serverTools);

      expect(server.status).toBe("pending");
    });

    it("keeps servers with the same name but a different URL apart", () => {
      const rows = rowsFor(serverTools);

      expect(rows.map((row: any) => row.id)).toEqual(["sn-1", "other"]);
    });

    it("lists a duplicated tool name once and counts it once", () => {
      const [server] = rowsFor([
        { ...serverTools[0], toolNames: ["lookup"] },
        { ...serverTools[1], toolNames: ["lookup"] },
      ]);

      expect(server.toolNames).toEqual(["lookup"]);
      expect(server.toolsCount).toBe(1);
    });

    it("still counts tools that report a count but no names", () => {
      const [server] = rowsFor([
        { ...serverTools[0], toolCount: 3, toolNames: [] },
        { ...serverTools[1], toolNames: ["lookup"] },
      ]);

      expect(server.toolNames).toEqual(["lookup"]);
      expect(server.toolsCount).toBe(4);
    });

    it("does not credit the newest update to an older tool's owner", () => {
      const [server] = rowsFor([
        serverTools[0],
        { ...serverTools[1], lastModifiedUser: null },
      ]);

      expect(server.updatedAt).toBe("2026-06-28T10:00:00Z");
      expect(server.owner).toBe("N/A");
    });

    it("keeps URLs that differ only by case apart", () => {
      const rows = rowsFor([
        { ...serverTools[0], mcpUrl: "https://host/TeamA/mcp" },
        { ...serverTools[1], mcpUrl: "https://host/teama/mcp" },
      ]);

      expect(rows).toHaveLength(2);
    });

    it("lays the drawer tool list out as a single column", () => {
      expect(toolsDashboardStyles.toolList).toEqual(
        expect.objectContaining({
          display: "flex",
          flexDirection: "column",
          flexWrap: "nowrap",
        }),
      );
    });

    it("lists the tools of a merged server one per line in the drawer", () => {
      mockUseList.mockReturnValue({ data: serverTools, isLoading: false });
      render(<ToolsDashboard />);
      const merged = within(screen.getByTestId("row-sn-1"));

      fireEvent.click(merged.getByRole("link", { name: "servicenow" }));

      const list = within(screen.getByRole("dialog")).getByRole("list", {
        name: "Tools",
      });
      expect(
        within(list)
          .getAllByRole("listitem")
          .map((item) => item.textContent),
      ).toEqual(["create_incident", "look_user_by_email"]);
    });
  });

  describe("owner of migration-seeded tools", () => {
    const seeded = (lastModifiedUser: string | null) => ({
      id: "seeded",
      lastModifiedDate: "2026-04-28T10:00:00Z",
      lastModifiedUser,
      mcpServerName: "servicenow",
      mcpUrl: "https://mcp.example.com/servicenow",
      name: "servicenow",
      status: "active",
      toolCount: 1,
      toolNames: ["lookup"],
    });
    const ownerInTable = (lastModifiedUser: string | null) => {
      mockUseList.mockReturnValue({
        data: [seeded(lastModifiedUser)],
        isLoading: false,
      });
      render(<ToolsDashboard />);
      const props = mockListingPageTemplate.mock.calls[0][0];
      return props.source.selectRows([seeded(lastModifiedUser)])[0].owner;
    };

    it.each([
      "alembic_migration_script",
      "alembic_202609220001",
      "ALEMBIC_Migration",
    ])("shows System instead of %s", (owner) => {
      expect(ownerInTable(owner)).toBe("System");
    });

    it("shows System for a migration owner in the drawer too", () => {
      mockUseList.mockReturnValue({
        data: [seeded("alembic_migration_script")],
        isLoading: false,
      });
      render(<ToolsDashboard />);

      fireEvent.click(screen.getByRole("link", { name: "servicenow" }));

      const drawer = within(screen.getByRole("dialog"));
      expect(drawer.getByText("System")).toBeInTheDocument();
      expect(drawer.queryByText(/alembic/i)).not.toBeInTheDocument();
    });

    it("leaves a real owner alone", () => {
      expect(ownerInTable("anurag.batra@okta.com")).toBe(
        "anurag.batra@okta.com",
      );
    });

    it("still shows N/A when there is no owner", () => {
      expect(ownerInTable(null)).toBe("N/A");
      expect(ownerInTable("   ")).toBe("N/A");
    });

    it("shows System for a merged server whose newest tool was seeded by a migration", () => {
      mockUseList.mockReturnValue({ data: [], isLoading: false });
      render(<ToolsDashboard />);
      const props = mockListingPageTemplate.mock.calls[0][0];
      const [server] = props.source.selectRows([
        {
          ...seeded("Older Owner"),
          id: "a",
          lastModifiedDate: "2026-01-01T00:00:00Z",
        },
        {
          ...seeded("alembic_migration_script"),
          id: "b",
          lastModifiedDate: "2026-06-01T00:00:00Z",
        },
      ]);

      expect(server.owner).toBe("System");
    });
  });

  it("shows N/A in the drawer for a server without tools", () => {
    mockUseList.mockReturnValue({
      data: [{ id: "empty", name: "empty", toolNames: [] }],
      isLoading: false,
    });
    render(<ToolsDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "empty" }));

    const drawer = within(screen.getByRole("dialog"));
    expect(drawer.queryByRole("list")).not.toBeInTheDocument();
    expect(drawer.getAllByText("N/A").length).toBeGreaterThan(0);
  });

  it("shows the last updated date and time in the list column (BTGAI-3169)", () => {
    render(<ToolsDashboard />);

    const props = mockListingPageTemplate.mock.calls[0][0];
    const [kendra, servicenow] = props.source.selectRows(tools);
    const updatedAtColumn = props.columns.find(
      (column: any) => column.id === "updatedAt",
    );

    // mm/dd/yyyy, hh:mm AM/PM in UTC (BTGAI-3444).
    expect(updatedAtColumn.renderCell(kendra)).toBe("06/28/2026, 10:30 AM");
    expect(updatedAtColumn.renderCell(servicenow)).toBe("06/28/2026, 10:30 AM");
    expect(
      updatedAtColumn.renderCell({ ...kendra, updatedAt: undefined }),
    ).toBe("N/A");
    expect(updatedAtColumn.sortValue(kendra)).toBe(
      Date.UTC(2026, 5, 28, 10, 30),
    );
    expect(updatedAtColumn.sortValue({ ...kendra, updatedAt: undefined })).toBe(
      null,
    );
  });

  it("shows the last updated date and time in the drawer (BTGAI-3169)", () => {
    render(<ToolsDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "Kendra MCP" }));

    expect(
      within(screen.getByRole("dialog")).getByText("06/28/2026, 10:30 AM"),
    ).toBeInTheDocument();
  });

  it("renders status filters with localized labels", () => {
    render(<ToolsDashboard />);

    const props = mockListingPageTemplate.mock.calls[0][0];
    const rows = props.source.selectRows(tools);
    const [statusFilter] = props.filters(rows);

    expect(statusFilter.label).toBe("Status");
    expect(statusFilter.options.map((option: any) => option.value)).toEqual(
      TOOL_STATUS_VALUES,
    );
    expect(
      statusFilter.options.map((option: any) => option.label).sort(),
    ).toEqual(["Active", "Disabled", "Pending"]);
    expect(statusFilter.matcher(rows[0], "active")).toBe(true);
    expect(statusFilter.matcher(rows[1], "active")).toBe(false);
  });

  it("appends a status the API sends that the UI does not know yet", () => {
    render(<ToolsDashboard />);

    const props = mockListingPageTemplate.mock.calls[0][0];
    const rows = props.source.selectRows([
      ...tools,
      { ...tools[0], id: "tool-3", name: "jira", status: "retired" },
    ]);
    const [statusFilter] = props.filters(rows);

    expect(statusFilter.options.at(-1)).toEqual({
      label: "retired",
      value: "retired",
    });
  });

  it("shows a tooltip for MCP server tool names", async () => {
    const user = userEvent.setup();

    render(<ToolsDashboard />);

    expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

    await user.hover(screen.getByText("10"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "search, answer",
    );
    await user.unhover(screen.getByText("10"));

    await user.hover(screen.getByText("2"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      "create_ticket, get_ticket",
    );
  });

  it("opens the common resource details drawer when an MCP server name is clicked", () => {
    render(<ToolsDashboard />);

    fireEvent.click(screen.getByRole("link", { name: "Kendra MCP" }));

    const drawer = within(screen.getByRole("dialog"));

    expect(drawer.getByText("Kendra MCP")).toBeInTheDocument();
    expect(drawer.getByText("Status")).toBeInTheDocument();
    expect(drawer.getByText("ACTIVE")).toBeInTheDocument();
    expect(drawer.getByText("MCP URL")).toBeInTheDocument();
    expect(drawer.getByText("https://mcp.example.com/mcp")).toBeInTheDocument();
    expect(drawer.queryByText("AWS secret name")).not.toBeInTheDocument();
    expect(drawer.getByText("Authentication method")).toBeInTheDocument();
    expect(drawer.getByText("Auth0 machine-to-machine")).toBeInTheDocument();
    expect(drawer.getByText("Health check")).toBeInTheDocument();
    expect(drawer.getByText("Healthy")).toBeInTheDocument();
    expect(drawer.getAllByText("Tools").length).toBeGreaterThan(0);
    const toolList = drawer.getByRole("list", { name: "Tools" });
    expect(
      within(toolList)
        .getAllByRole("listitem")
        .map((item) => item.textContent),
    ).toEqual(["search", "answer"]);
    expect(mockUseHealthcheck).toHaveBeenCalledWith({
      mcpUrl: "https://mcp.example.com/mcp",
    });
  });

  it("opens the details drawer from the row action menu", () => {
    render(<ToolsDashboard />);

    fireEvent.click(screen.getAllByRole("button", { name: "View" })[0]);

    expect(screen.getByRole("dialog")).toHaveTextContent("Kendra MCP");
  });

  it("opens the Odyssey register-disabled dialog", () => {
    render(<ToolsDashboard />);

    fireEvent.click(screen.getByRole("button", { name: "Register tool" }));

    expect(screen.getByRole("dialog")).toHaveTextContent(
      "Tool registration disabled",
    );
    expect(
      screen.getByRole("link", {
        name: "#oktaonestudio-uat-tool-requests",
      }),
    ).toHaveAttribute(
      "href",
      "https://okta.enterprise.slack.com/archives/C0BMJVBS9L2",
    );
  });
});
