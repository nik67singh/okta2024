import { render, screen } from "@testing-library/react";
import type { UseFormReturn } from "react-hook-form";
import { CollectionSource } from "@/features/collections/unified-collection";
import { ToolsSection } from "./tools-section";
import type { SkillFormValues } from "./types";

describe("ToolsSection datasource links", () => {
  it("only renders http and https datasource URLs as links", () => {
    const form = {
      watch: jest.fn((field: keyof SkillFormValues) => {
        if (field === "collection_id") return "collection-1";
        if (field === "collection_source") return CollectionSource.UDP;
        return undefined;
      }),
      setValue: jest.fn(),
    } as unknown as UseFormReturn<SkillFormValues>;

    render(
      <ToolsSection
        form={form}
        selectedToolIds={new Set(["udp-rag-tool"])}
        onToolsChange={jest.fn()}
        tools={[{ id: "udp-rag-tool", name: "UDP RAG MCP" }]}
        loadingTools={false}
        collections={[
          {
            id: "collection-1",
            name: "Test collection",
            source: CollectionSource.UDP,
            details: [
              {
                id: "safe",
                datasource_name: "Safe source",
                datasource_url: "  https://example.com/docs  ",
              },
              {
                id: "javascript",
                datasource_name: "JavaScript source",
                datasource_url: "javascript:alert(document.domain)",
              },
              {
                id: "data",
                datasource_name: "Data source",
                datasource_url: "data:text/html,<script>alert(1)</script>",
              },
            ],
          },
        ]}
        collectionsLoading={false}
      />,
    );

    expect(screen.getAllByRole("link")).toHaveLength(1);
    const safeLink = screen.getByRole("link");
    expect(safeLink).toHaveAttribute("href", "https://example.com/docs");
    expect(safeLink).toHaveAttribute("title", "https://example.com/docs");
    expect(
      screen.queryByTitle("javascript:alert(document.domain)"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByTitle("data:text/html,<script>alert(1)</script>"),
    ).not.toBeInTheDocument();
  });
});

describe("ToolsSection inherited-binding notice", () => {
  const baseForm = () =>
    ({
      watch: jest.fn((field: keyof SkillFormValues) => {
        if (field === "collection_id") return "collection-1";
        if (field === "collection_source") return CollectionSource.UDP;
        return undefined;
      }),
      setValue: jest.fn(),
    }) as unknown as UseFormReturn<SkillFormValues>;

  const baseProps = {
    selectedToolIds: new Set(["udp-rag-tool"]),
    onToolsChange: jest.fn(),
    tools: [{ id: "udp-rag-tool", name: "UDP RAG MCP" }],
    loadingTools: false,
    collections: [
      {
        id: "collection-1",
        name: "Test collection",
        source: CollectionSource.UDP,
        details: [],
      },
    ],
    collectionsLoading: false,
  };

  it("names the source skill when this draft is a clone with an inherited binding", () => {
    render(
      <ToolsSection
        {...baseProps}
        form={baseForm()}
        sourceSkillName="Legal Advisor"
      />,
    );

    expect(
      screen.getByText(/inherited from "Legal Advisor"/),
    ).toBeInTheDocument();
  });

  it("says nothing when the skill was not cloned", () => {
    render(
      <ToolsSection
        {...baseProps}
        form={baseForm()}
        sourceSkillName={null}
      />,
    );

    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByText(/inherited from/)).not.toBeInTheDocument();
  });

  it("says nothing for a clone that has no RAG binding to inherit", () => {
    const form = {
      watch: jest.fn((field: keyof SkillFormValues) => {
        // No collection_id: a clone of a tools-only skill has nothing to disclose.
        if (field === "collection_source") return CollectionSource.UDP;
        return undefined;
      }),
      setValue: jest.fn(),
    } as unknown as UseFormReturn<SkillFormValues>;

    render(
      <ToolsSection
        {...baseProps}
        form={form}
        sourceSkillName="Legal Advisor"
      />,
    );

    expect(screen.queryByText(/inherited from/)).not.toBeInTheDocument();
  });
});
