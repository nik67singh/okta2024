import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import { apiClient } from "@/lib/apiClient";
import { MyStatusWidget } from "./MyStatus";

jest.mock("@/lib/apiClient", () => ({
  apiClient: { dashboard: { overview: jest.fn() } },
}));
jest.mock("highcharts", () => ({ __esModule: true, default: {} }));
jest.mock("highcharts-react-official", () => ({
  __esModule: true,
  default: ({
    options,
  }: {
    options: {
      plotOptions: {
        pie: {
          colorByPoint: boolean;
          dataLabels: { enabled: boolean };
          innerSize: string;
          size: string;
        };
      };
    };
  }) => (
    <div
      data-color-by-point={String(options.plotOptions.pie.colorByPoint)}
      data-data-labels={String(options.plotOptions.pie.dataLabels.enabled)}
      data-inner-size={options.plotOptions.pie.innerSize}
      data-size={options.plotOptions.pie.size}
      data-testid="highcharts"
    />
  ),
}));

const mockFetch = jest.mocked(apiClient.dashboard.overview);
const summary = (statuses: Record<string, number>) => ({
  error: null,
  statuses,
  total: Object.values(statuses).reduce((total, value) => total + value, 0),
});

function renderStatus() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MyStatusWidget />
    </QueryClientProvider>,
  );
}

describe("MyStatus", () => {
  beforeEach(() => mockFetch.mockReset());

  it("shows a structural shimmer for every status panel while loading", () => {
    mockFetch.mockReturnValue(new Promise(() => undefined));
    renderStatus();

    expect(screen.getByRole("region", { name: "My status" })).toHaveAttribute(
      "aria-busy",
      "true",
    );
    for (const label of [
      "Coworker skill",
      "Data sources",
      "Latest experiments",
      "Tools",
    ]) {
      expect(screen.getByLabelText(label)).toBeInTheDocument();
    }
  });

  it("renders all overview totals and status counts", async () => {
    mockFetch.mockResolvedValue({
      coworkerSkills: summary({
        Active: 2,
        Pending: 1,
        Draft: 0,
        Staging: 0,
        Failed: 0,
      }),
      dataSources: summary({ Active: 1, Pending: 0, Draft: 1, Failed: 0 }),
      experiments: summary({ Passed: 3, Failed: 1 }),
      tools: summary({ Active: 4, Pending: 0, Disabled: 0 }),
    });
    renderStatus();

    expect(
      await screen.findByRole("heading", { name: "Coworker skill" }),
    ).toBeInTheDocument();
    expect(
      screen
        .getAllByRole("img")
        .map((chart) => chart.getAttribute("aria-label")),
    ).toEqual(["3 total", "2 total", "4 total", "4 total"]);
    for (const chart of screen.getAllByTestId("highcharts")) {
      expect(chart).toHaveAttribute("data-inner-size", "70%");
      expect(chart).toHaveAttribute("data-size", "100%");
      expect(chart).toHaveAttribute("data-color-by-point", "true");
      expect(chart).toHaveAttribute("data-data-labels", "false");
    }
    expect(mockFetch).toHaveBeenCalledTimes(1);
  });

  it("links coworker skill totals and statuses to exact filtered views", async () => {
    mockFetch.mockResolvedValue({
      coworkerSkills: summary({
        Draft: 1,
        Staging: 1,
        Pending: 1,
        Active: 2,
        Failed: 1,
        Deactivated: 1,
      }),
    });
    renderStatus();

    expect(
      await screen.findByRole("link", { name: "View all coworker skills" }),
    ).toHaveAttribute("href", "/coworker-skills?owner=mine");
    for (const [status, count] of [
      ["draft", 1],
      ["staging", 1],
      ["pending", 1],
      ["active", 2],
      ["failed", 1],
      ["deactivated", 1],
    ] as const) {
      expect(
        screen.getByRole("link", {
          name: `View ${status} coworker skills: ${count}`,
        }),
      ).toHaveAttribute(
        "href",
        `/coworker-skills?owner=mine&dashboardStatus=${status}`,
      );
    }
  });

  it("links every tool status to its filtered listing", async () => {
    mockFetch.mockResolvedValue({
      tools: summary({ Active: 4, Pending: 2, Disabled: 1 }),
    });
    renderStatus();

    for (const [status, count] of [
      ["active", 4],
      ["pending", 2],
      ["disabled", 1],
    ] as const) {
      expect(
        await screen.findByRole("link", {
          name: `View ${status} tools: ${count}`,
        }),
      ).toHaveAttribute("href", `/tools?status=${status}`);
    }
  });

  it("links every status panel to its corresponding filtered listing", async () => {
    mockFetch.mockResolvedValue({
      coworkerSkills: summary({ Active: 2 }),
      dataSources: summary({ Active: 1, Pending: 1 }),
      experiments: summary({ Passed: 3, Failed: 1 }),
      tools: summary({ Active: 4, Pending: 1 }),
    });
    renderStatus();

    expect(
      await screen.findByRole("link", { name: "View all data sources" }),
    ).toHaveAttribute(
      "href",
      "/udp-rag?tab=data-sources&dataSourceOwnership=mine",
    );
    expect(
      screen.getByRole("link", { name: "View pending data sources: 1" }),
    ).toHaveAttribute(
      "href",
      "/udp-rag?tab=data-sources&dataSourceOwnership=mine&dataSourceStatus=pending",
    );
    expect(
      screen.getByRole("link", { name: "View all latest experiments" }),
    ).toHaveAttribute("href", "/datasets?runBy=mine");
    expect(
      screen.getByRole("link", { name: "View passed latest experiments: 3" }),
    ).toHaveAttribute("href", "/datasets?runBy=mine");
    expect(
      screen.getByRole("link", { name: "View all tools" }),
    ).toHaveAttribute("href", "/tools");
    expect(
      screen.getByRole("link", { name: "View active tools: 4" }),
    ).toHaveAttribute("href", "/tools?status=active");
  });

  it("retries only the failed section", async () => {
    mockFetch
      .mockResolvedValueOnce({
        coworkerSkills: summary({ Active: 1 }),
        dataSources: { error: "Unable", statuses: {}, total: 0 },
        experiments: summary({ Passed: 1, Failed: 0 }),
        tools: summary({ Active: 1 }),
      })
      .mockResolvedValueOnce({ dataSources: summary({ Active: 2 }) });
    renderStatus();

    fireEvent.click(await screen.findByRole("button", { name: "Retry" }));
    await waitFor(() => expect(mockFetch).toHaveBeenCalledTimes(2));
    expect(mockFetch.mock.calls[1]?.[0]).toEqual({ section: "dataSources" });
  });

  it("renders a neutral donut with a centered zero for empty sections", async () => {
    mockFetch.mockResolvedValue({
      coworkerSkills: summary({ Active: 0, Pending: 0, Draft: 0, Failed: 0 }),
      dataSources: summary({ Active: 0, Pending: 0, Draft: 0, Failed: 0 }),
      experiments: summary({ Passed: 0, Failed: 0 }),
      tools: summary({ Active: 0, Pending: 0, Disabled: 0 }),
    });
    renderStatus();

    for (const chart of await screen.findAllByTestId("highcharts")) {
      expect(chart).toHaveAttribute("data-data-labels", "false");
    }
    expect(screen.getAllByRole("img", { name: "0 total" })).toHaveLength(4);
  });
});
