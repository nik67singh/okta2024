import { render, screen, waitFor, within } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { ExpertAgentDraft } from "../types";
import { ChooseMcpToolsStep } from "./ChooseMcpToolsStep";

// BTGAI-3954: the Description column used to be a link to the server's MCP URL, which in
// production is an internal AWS load balancer address. BTGAI-4145 then removed the Description and
// Parameters columns and the expand panel altogether; the address must still never show.
const LOAD_BALANCER_URL =
  "http://internal-okta-mcp-alb-prod-868138830.us-west-2.elb.amazonaws.com/servicenow/mcp";

const mockUseList = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: { tools: { useList: () => mockUseList() } },
}));

const tool = (id: string, toolName: string, description?: string) => ({
  id,
  name: "servicenow",
  mcpServerName: "servicenow",
  mcpUrl: LOAD_BALANCER_URL,
  toolNames: [toolName],
  status: "active",
  toolDetails: description ? [{ name: toolName, description }] : [],
});

function setup() {
  const context = {
    data: { selectedToolIds: [] },
    mode: "create",
    updateData: jest.fn(),
  } as unknown as WorkflowStepContext<ExpertAgentDraft>;
  return render(
    <OdysseyProvider>
      <ChooseMcpToolsStep context={context} />
    </OdysseyProvider>,
  );
}

const rowFor = (toolName: string) =>
  screen.getByText(toolName.replaceAll("_", "-")).closest("tr")!;

beforeEach(() => {
  mockUseList.mockReturnValue({
    data: [
      tool("1", "create_incident", "Opens a ServiceNow incident"),
      tool("2", "get_incident"),
    ],
    isLoading: false,
    isError: false,
  });
});

const columnTitles = () =>
  screen
    .getAllByRole("columnheader")
    .map((header) => header.textContent?.trim());

it("shows the tool name, server name and status, and nothing else", async () => {
  setup();
  await waitFor(() => expect(rowFor("create_incident")).toBeInTheDocument());

  const titles = columnTitles().filter(Boolean);
  expect(titles).toEqual(["Tool name", "Server name", "Status"]);
});

it("has no Description or Parameters column, whether or not the tool has a description", async () => {
  setup();
  await waitFor(() => expect(rowFor("create_incident")).toBeInTheDocument());

  expect(
    screen.queryByRole("columnheader", { name: "Description" }),
  ).toBeNull();
  expect(screen.queryByRole("columnheader", { name: "Parameters" })).toBeNull();
  // The description a tool does have is not shown anywhere on the row.
  expect(
    screen.queryByText("Opens a ServiceNow incident"),
  ).not.toBeInTheDocument();
});

it("has no expand control, since the only thing it showed was the parameters", async () => {
  setup();
  await waitFor(() => expect(rowFor("create_incident")).toBeInTheDocument());

  expect(screen.queryByRole("button", { name: /expand/i })).toBeNull();
  expect(screen.queryByText("Parameters")).toBeNull();
});

it("still lets a tool be selected", async () => {
  const context = {
    data: { selectedToolIds: [] },
    mode: "create",
    updateData: jest.fn(),
  } as unknown as WorkflowStepContext<ExpertAgentDraft>;
  render(
    <OdysseyProvider>
      <ChooseMcpToolsStep context={context} />
    </OdysseyProvider>,
  );
  await waitFor(() => expect(rowFor("create_incident")).toBeInTheDocument());

  within(rowFor("create_incident")).getByRole("checkbox").click();

  await waitFor(() =>
    expect(context.updateData).toHaveBeenCalledWith({ selectedToolIds: ["1"] }),
  );
});

it("shows the server's display name, falling back to the registered name", async () => {
  mockUseList.mockReturnValue({
    data: [
      {
        ...tool("1", "create_incident"),
        name: "sn-registration",
        mcpServerName: "ServiceNow",
      },
      {
        ...tool("2", "get_incident"),
        name: "kendra-registration",
        mcpServerName: undefined,
      },
    ],
    isLoading: false,
    isError: false,
  });
  setup();
  await waitFor(() => expect(rowFor("create_incident")).toBeInTheDocument());

  expect(
    within(rowFor("create_incident")).getByText("ServiceNow"),
  ).toBeVisible();
  expect(
    within(rowFor("create_incident")).queryByText("sn-registration"),
  ).toBeNull();
  expect(
    within(rowFor("get_incident")).getByText("kendra-registration"),
  ).toBeVisible();
});

it("shows each tool's status", async () => {
  mockUseList.mockReturnValue({
    data: [{ ...tool("1", "create_incident"), status: "disabled" }],
    isLoading: false,
    isError: false,
  });
  setup();
  await waitFor(() => expect(rowFor("create_incident")).toBeInTheDocument());

  expect(within(rowFor("create_incident")).getByText("DISABLED")).toBeVisible();
});

it("never links to the MCP server's address", async () => {
  const { container } = setup();
  await waitFor(() => expect(rowFor("create_incident")).toBeInTheDocument());

  expect(screen.queryByRole("link")).toBeNull();
  expect(container.innerHTML).not.toContain(LOAD_BALANCER_URL);
  expect(document.body.innerHTML).not.toContain("elb.amazonaws.com");
});
