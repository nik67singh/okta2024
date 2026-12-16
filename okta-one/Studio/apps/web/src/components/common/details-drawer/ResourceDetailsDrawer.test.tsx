import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ResourceDetailsDrawer } from "./ResourceDetailsDrawer";
import { SubtitleDrawer } from "./SubtitleDrawer";

jest.mock("@okta/odyssey-react-mui", () => ({
  Box: ({ children, ...props }: any) => <div {...props}>{children}</div>,
  Heading5: ({ children }: any) => <h5>{children}</h5>,
  Paragraph: ({ children }: any) => <p>{children}</p>,
  Button: ({ isDisabled, label, ariaLabel, onClick, variant }: any) => (
    <button
      aria-label={ariaLabel}
      data-variant={variant}
      disabled={isDisabled}
      onClick={onClick}
    >
      {label}
    </button>
  ),
  Callout: ({ text, title }: any) => (
    <div role="alert">
      {title} {text}
    </div>
  ),
  CircularProgress: ({ ariaLabel }: any) => <div aria-label={ariaLabel} />,
  Drawer: ({
    children,
    isOpen,
    onClose,
    primaryCallToActionComponent,
    secondaryCallToActionComponent,
    tertiaryCallToActionComponent,
    testId,
    title,
  }: any) =>
    isOpen ? (
      <aside
        aria-label={title}
        data-se={testId}
      >
        <h2>{title}</h2>
        <button onClick={onClose}>Close details</button>
        <div>{children}</div>
        <footer>
          {secondaryCallToActionComponent}
          {tertiaryCallToActionComponent}
          {primaryCallToActionComponent}
        </footer>
      </aside>
    ) : null,
  EmptyState: ({ description, heading }: any) => (
    <div>
      <h3>{heading}</h3>
      <p>{description}</p>
    </div>
  ),
}));

type Detail = {
  description: string;
  id: string;
  name: string;
};

const detail: Detail = {
  description: "Handles approvals",
  id: "skill-1",
  name: "Expense approval",
};

function getRenderedStylesText() {
  return `${document.head.textContent ?? ""}${document.body.textContent ?? ""}`;
}

describe("ResourceDetailsDrawer", () => {
  it.each(["Request failed", {}, new Error("")])(
    "renders safe error feedback for %j",
    (error) => {
      render(
        <ResourceDetailsDrawer
          isOpen
          title="Details"
          onClose={jest.fn()}
          source={{ type: "data", error }}
          renderDetails={() => <p>Body</p>}
        />,
      );
      expect(screen.getByRole("alert")).not.toBeEmptyDOMElement();
      if (typeof error === "string")
        expect(screen.getByRole("alert")).toHaveTextContent(error);
      expect(screen.queryByText("Body")).not.toBeInTheDocument();
    },
  );

  it("supports custom loading, empty, and retryable error states", async () => {
    const retry = jest.fn();
    const useGet = jest.fn().mockReturnValue({ isLoading: true });
    const view = () => (
      <ResourceDetailsDrawer
        isOpen
        title="Details"
        onClose={jest.fn()}
        source={{ type: "query", params: {}, useGet }}
        loadingState={<p>Fetching details</p>}
        emptyState={<p>No record</p>}
        errorState={(state) => (
          <button onClick={() => void state.refetch?.()}>Retry details</button>
        )}
        renderDetails={() => <p>Body</p>}
      />
    );
    const { rerender } = render(view());
    expect(screen.getByText("Fetching details")).toBeVisible();
    useGet.mockReturnValue({});
    rerender(view());
    expect(screen.getByText("No record")).toBeVisible();
    useGet.mockReturnValue({ isError: true, refetch: retry });
    rerender(view());
    await userEvent.click(
      screen.getByRole("button", { name: "Retry details" }),
    );
    expect(retry).toHaveBeenCalledTimes(1);
    useGet.mockReturnValue({ data: detail });
    rerender(view());
    expect(screen.getByText("Body")).toBeVisible();
  });

  it("preserves disabled actions and explicit variants", async () => {
    const onClick = jest.fn();
    render(
      <ResourceDetailsDrawer
        isOpen
        title="Details"
        onClose={jest.fn()}
        source={{ type: "data", data: detail }}
        primaryAction={{
          label: "Delete",
          variant: "danger",
          isDisabled: true,
          onClick,
        }}
        renderDetails={() => <p>Body</p>}
      />,
    );
    const button = screen.getByRole("button", { name: "Delete" });
    expect(button).toHaveAttribute("data-variant", "danger");
    expect(button).toBeDisabled();
    await userEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
  });

  it.each(["primary", "secondary", "tertiary"] as const)(
    "renders the %s subtitle drawer action and optional dividers",
    async (slot) => {
      const onAction = jest.fn();
      const { rerender } = render(
        <SubtitleDrawer
          isOpen
          title="Details"
          subtitle="Parent"
          ariaLabel="Close details"
          onClose={jest.fn()}
          hasDividers
          {...{
            [`${slot}CallToActionComponent`]: (
              <button onClick={onAction}>Action</button>
            ),
          }}
        >
          Body
        </SubtitleDrawer>,
      );
      const action = screen.getByRole("button", { name: "Action" });
      expect(action.closest("footer")).not.toBeNull();
      await userEvent.click(action);
      expect(onAction).toHaveBeenCalledTimes(1);
      rerender(
        <SubtitleDrawer
          isOpen
          title="Details"
          subtitle={null}
          ariaLabel="Close details"
          onClose={jest.fn()}
          variant="persistent"
          hasDividers={false}
        >
          Body
        </SubtitleDrawer>,
      );
      expect(
        screen.queryByRole("button", { name: "Action" }),
      ).not.toBeInTheDocument();
      expect(screen.queryByText("Parent")).not.toBeInTheDocument();
      expect(screen.getByRole("dialog")).toHaveAttribute("aria-modal", "false");
    },
  );

  it("preserves the header and focused body when a subtitle arrives or data refetches", () => {
    const view = (data?: Detail, isLoading = false) => (
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        title="Details"
        subtitle={(state) => (state.data ? "Clone attribution" : null)}
        source={{ type: "data", data, isLoading }}
        renderDetails={() => (
          <input
            aria-label="Body field"
            defaultValue="preserved"
          />
        )}
      />
    );
    const { rerender } = render(view(undefined, true));
    const header = screen.getByRole("heading", { name: "Details" });
    rerender(view(detail));
    expect(screen.getByRole("heading", { name: "Details" })).toBe(header);
    const input = screen.getByRole("textbox", { name: "Body field" });
    input.focus();
    rerender(view(detail, true));
    expect(screen.getByRole("textbox", { name: "Body field" })).toBe(input);
    expect(input).toHaveFocus();
  });

  it("renders linked subtitles in the header above the scrollable details", async () => {
    const onClose = jest.fn();
    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={onClose}
        title="Cloned agent"
        subtitle={<a href="/coworker-skills/parent">Parent agent</a>}
        source={{ type: "data", data: detail }}
        renderDetails={() => <p>Details body</p>}
      />,
    );
    const link = screen.getByRole("link", { name: "Parent agent" });
    expect(link.closest("header")).not.toBeNull();
    expect(
      screen.getByRole("heading", { name: "Cloned agent" }).closest("header"),
    ).toBe(link.closest("header"));
    expect(screen.getByText("Details body").closest("header")).toBeNull();
    await userEvent.click(
      screen.getByRole("button", { name: "Close details" }),
    );
    expect(onClose).toHaveBeenCalled();
  });
  it("renders direct data with custom details", () => {
    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ data: detail, type: "data" }}
        title={(state) => state.data?.name ?? "Details"}
      />,
    );

    expect(
      screen.getByRole("heading", { name: "Expense approval" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Handles approvals")).toBeInTheDocument();
  });

  it("applies a wider responsive drawer width", () => {
    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ data: detail, type: "data" }}
        title="Details"
      />,
    );

    expect(screen.getByLabelText("Details")).toHaveAttribute(
      "data-se",
      "resource-details-drawer",
    );
    expect(getRenderedStylesText()).toContain("inline-size: min(40rem, 100vw)");
  });

  it("keeps the internal drawer layout full height for sticky footer actions", () => {
    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        primaryAction={{ label: "Save" }}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ data: detail, type: "data" }}
        title="Details"
      />,
    );

    expect(getRenderedStylesText()).toContain("overflow: hidden");
    expect(getRenderedStylesText()).toContain(
      ".MuiDrawer-paper > div { block-size: 100%; min-block-size: 100%; }",
    );
  });

  it("allows drawer width to be customized", () => {
    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ data: detail, type: "data" }}
        testId="custom-details-drawer"
        title="Details"
        width="44rem"
      />,
    );

    expect(screen.getByLabelText("Details")).toHaveAttribute(
      "data-se",
      "custom-details-drawer",
    );
    expect(getRenderedStylesText()).toContain("inline-size: min(44rem, 100vw)");
  });

  it("supports a large drawer size", () => {
    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        size="lg"
        source={{ data: detail, type: "data" }}
        title="Large drawer"
      />,
    );

    expect(screen.getByLabelText("Large drawer")).toHaveAttribute(
      "data-se",
      "resource-details-drawer",
    );
    expect(getRenderedStylesText()).toContain("inline-size: min(44rem, 100vw)");
  });

  it("renders query source data from an apiClient hook", () => {
    const useGet = jest.fn(() => ({ data: { item: detail } }));

    render(
      <ResourceDetailsDrawer<{ skillId: string }, { item: Detail }, Detail>
        isOpen
        onClose={jest.fn()}
        renderDetails={(item) => <p>{item.description}</p>}
        source={{
          params: { skillId: "skill-1" },
          selectData: (data) => data.item,
          type: "query",
          useGet,
        }}
        title="Expert agent details"
      />,
    );

    expect(useGet).toHaveBeenCalledWith({ skillId: "skill-1" }, undefined);
    expect(screen.getByText("Handles approvals")).toBeInTheDocument();
  });

  it("renders loading, error, and empty states", () => {
    const { rerender } = render(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ isLoading: true, type: "data" }}
        title="Details"
      />,
    );

    expect(screen.getByRole("status")).toBeInTheDocument();

    rerender(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ error: new Error("Nope"), type: "data" }}
        title="Details"
      />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Nope");

    rerender(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ type: "data" }}
        title="Details"
      />,
    );

    expect(screen.getByText("No details available")).toBeInTheDocument();
  });

  it("renders footer actions and close behavior", async () => {
    const user = userEvent.setup();
    const onClose = jest.fn();
    const onEdit = jest.fn();

    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={onClose}
        primaryAction={{ label: "Edit", onClick: onEdit }}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        secondaryAction={{ label: "Secondary" }}
        source={{ data: detail, type: "data" }}
        tertiaryAction={{ label: "Actions" }}
        title="Details"
      />,
    );

    await user.click(screen.getByRole("button", { name: "Edit" }));
    expect(onEdit).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Close details" }));
    expect(onClose).toHaveBeenCalled();
  });

  it("does not render hidden generated actions", () => {
    render(
      <ResourceDetailsDrawer
        isOpen
        onClose={jest.fn()}
        primaryAction={{ isHidden: true, label: "Hidden" }}
        renderDetails={(item: Detail) => <p>{item.description}</p>}
        source={{ data: detail, type: "data" }}
        title="Details"
      />,
    );

    expect(
      screen.queryByRole("button", { name: "Hidden" }),
    ).not.toBeInTheDocument();
  });
});
