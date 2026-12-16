import { render, screen, waitFor } from "@testing-library/react";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { DataSourceDocuments } from "./index";

const sourceResponse = { name: "RohithTest" };
const documentsResponse = {
  total: 2,
  items: [
    {
      id: "doc-1",
      title: "Onboarding guide",
      content_url: null,
      item_type: "page",
      external_id: null,
      first_indexed_at: "2026-07-17T00:00:00Z",
      pipeline: {
        status: "indexed",
        error_summary: null,
        last_indexed_at: "2026-09-02T00:00:00Z",
        last_embedded_at: null,
        last_chunked_at: null,
      },
    },
    {
      id: "doc-2",
      title: "Broken page",
      content_url: null,
      item_type: "page",
      external_id: null,
      first_indexed_at: null,
      pipeline: {
        status: "failed",
        error_summary: "Parse error",
        last_indexed_at: null,
        last_embedded_at: null,
        last_chunked_at: null,
      },
    },
  ],
};

// Answers a request the way the Studio fetch layer expects: a status, JSON
// headers, and a parsed body.
function jsonResponse(body: unknown, ok = true, status = 200): Response {
  return {
    ok,
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: () => Promise.resolve(body),
    text: () => Promise.resolve(JSON.stringify(body)),
  } as unknown as Response;
}

const renderFeature = () =>
  render(
    <OdysseyProvider>
      <DataSourceDocuments dataSourceId="ds-1" />
    </OdysseyProvider>,
  );

describe("DataSourceDocuments", () => {
  beforeEach(() => {
    global.fetch = jest.fn((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes("/documents")) {
        return Promise.resolve(jsonResponse(documentsResponse));
      }
      return Promise.resolve(jsonResponse(sourceResponse));
    }) as unknown as typeof fetch;
  });

  it("loads the data source name and its first page of documents", async () => {
    renderFeature();

    expect(await screen.findByText("Onboarding guide")).toBeInTheDocument();
    expect(screen.getByText("Broken page")).toBeInTheDocument();
    expect(screen.getByText("RohithTest")).toBeInTheDocument();
  });

  it("shows each pipeline stage with its label", async () => {
    renderFeature();

    await screen.findByText("Onboarding guide");
    const onboardingRow = screen.getByText("Onboarding guide").closest("tr");
    const brokenRow = screen.getByText("Broken page").closest("tr");
    expect(onboardingRow).toHaveTextContent("Indexed");
    expect(brokenRow).toHaveTextContent("Failed");
  });

  it("shows the error summary for a failed document", async () => {
    renderFeature();

    expect(await screen.findByText("Parse error")).toBeInTheDocument();
  });

  it("reports a load failure instead of an empty table", async () => {
    global.fetch = jest.fn((input: RequestInfo | URL) => {
      if (String(input).includes("/documents")) {
        return Promise.resolve({
          ok: false,
          text: () => Promise.resolve("boom"),
        } as Response);
      }
      return Promise.resolve({
        ok: true,
        json: () => Promise.resolve(sourceResponse),
      } as Response);
    }) as unknown as typeof fetch;

    renderFeature();

    await waitFor(() =>
      expect(screen.getByText("Documents unavailable")).toBeInTheDocument(),
    );
  });

  it("still lists documents when the name lookup fails", async () => {
    global.fetch = jest.fn((input: RequestInfo | URL) => {
      if (String(input).includes("/documents")) {
        return Promise.resolve(jsonResponse(documentsResponse));
      }
      return Promise.reject(new Error("network down"));
    }) as unknown as typeof fetch;

    renderFeature();

    expect(await screen.findByText("Onboarding guide")).toBeInTheDocument();
    expect(screen.queryByText("Documents unavailable")).not.toBeInTheDocument();
  });
});
