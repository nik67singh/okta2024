import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { OdysseyProvider as BaseOdysseyProvider } from "@okta/odyssey-react-mui";
import type { ReactNode } from "react";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import { ReadOnlyUtterancesTable, ReviewUtterances } from "./ReviewUtterances";
import { normalizeCollisionMatches } from "./collision-matches";
import { formatDate } from "../../format-date";

let emotionRootElement: HTMLDivElement;
beforeEach(() => {
  emotionRootElement = document.createElement("div");
  document.body.append(emotionRootElement);
});
afterEach(() => {
  cleanup();
  emotionRootElement.remove();
});

function OdysseyProvider({ children }: { children: ReactNode }) {
  return (
    <BaseOdysseyProvider emotionRootElement={emotionRootElement}>
      {children}
    </BaseOdysseyProvider>
  );
}

function makeContext(
  utterances: string[],
  localUtteranceMetadata?: ExpertAgentDraft["localUtteranceMetadata"],
): WorkflowStepContext<ExpertAgentDraft> {
  return {
    data: {
      skillName: "IT agent",
      description: "IT support",
      categoryId: "it",
      owners: [],
      selectedCollectionId: "",
      selectedToolIds: [],
      systemInstruction: "Help employees",
      utterances,
      localUtteranceMetadata,
    },
    mode: "edit",
    updateData: jest.fn(),
    clearStepError: jest.fn(),
    goToStep: jest.fn(),
    markStepComplete: jest.fn(),
    setStepError: jest.fn(),
    setStepLoading: jest.fn(),
  };
}

describe("ReviewUtterances", () => {
  it("shows the complete read-only utterance in a bottom tooltip", async () => {
    const utterance =
      "A long employee request about account access and permissions. "
        .repeat(8)
        .trim();
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={makeContext([utterance])}
          collisionMatches={{}}
          hasCheckedCollisions={false}
        />
      </OdysseyProvider>,
    );
    const text = screen.getByText(utterance);
    expect(text).toHaveAttribute("tabindex", "0");
    fireEvent.mouseOver(text);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(utterance);
    expect(
      screen.getByRole("tooltip").closest(".MuiPopper-root"),
    ).toHaveAttribute("data-popper-placement", "bottom");
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });

  it("shows the last-modified date in a bottom tooltip without using creator metadata", async () => {
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={makeContext(["Reset password", "Unsaved"])}
          collisionMatches={{}}
          hasCheckedCollisions={false}
          persistedUtterances={[
            {
              utterance_id: "saved",
              utterance_text: "Reset password",
              last_updated_by: "editor@example.com",
              created_by: "different.creator@example.com",
              updated_at: "2026-03-05T14:30:00Z",
            },
          ]}
        />
      </OdysseyProvider>,
    );
    expect(
      screen.queryByText("different.creator@example.com"),
    ).not.toBeInTheDocument();
    expect(screen.queryByText("editor@example.com")).not.toBeInTheDocument();
    for (const name of ["Last modified on", "Collision"]) {
      expect(screen.getByRole("columnheader", { name })).toHaveStyle({
        textAlign: "center",
      });
    }
    const formatted = "03/05/2026, 02:30 PM";
    const cell = screen.getByText(formatted);
    expect(cell).toHaveAttribute("tabindex", "0");
    fireEvent.mouseOver(cell);
    expect(await screen.findByRole("tooltip")).toHaveTextContent(formatted);
  });
  it("shows the client-side updated_at for unsaved utterances and prefers the persisted value for saved ones", () => {
    const localTimestamp = "2026-04-10T09:15:00Z";
    const persistedTimestamp = "2026-03-05T14:30:00Z";
    const staleLocalTimestamp = "2026-05-01T08:00:00Z";
    const localUtteranceMetadata = {
      Unsaved: { created_by: "me@example.com", updated_at: localTimestamp },
      "Reset password": {
        created_by: "me@example.com",
        updated_at: staleLocalTimestamp,
      },
    };
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={makeContext(
            ["Reset password", "  Unsaved  "],
            localUtteranceMetadata,
          )}
          collisionMatches={{}}
          hasCheckedCollisions={false}
          localUtteranceMetadata={localUtteranceMetadata}
          persistedUtterances={[
            {
              utterance_id: "saved",
              utterance_text: "Reset password",
              last_updated_by: "editor@example.com",
              created_by: "different.creator@example.com",
              updated_at: persistedTimestamp,
            },
          ]}
        />
      </OdysseyProvider>,
    );
    expect(screen.getByText(formatDate(localTimestamp, ""))).toBeVisible();
    expect(screen.getByText(formatDate(persistedTimestamp, ""))).toBeVisible();
    expect(
      screen.queryByText(formatDate(staleLocalTimestamp, "")),
    ).not.toBeInTheDocument();
  });

  it("falls back to a dash for unsaved utterances without local metadata", () => {
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={makeContext(["Unsaved"])}
          collisionMatches={{}}
          hasCheckedCollisions={false}
          localUtteranceMetadata={{}}
        />
      </OdysseyProvider>,
    );
    const row = screen.getByText("Unsaved").closest("tr") as HTMLElement;
    // Cells: expand toggle, utterance, last modified on, collision.
    expect(within(row).getAllByRole("cell")[2]).toHaveTextContent("-");
  });

  it.each([
    ["High", "Reset password"],
    ["Medium", "Unlock account"],
    ["No collision", "Connect VPN"],
  ])(
    "filters the review by %s without hiding unresolved collision warnings",
    async (filter, expected) => {
      const context = makeContext([
        "Reset password",
        "Unlock account",
        "Connect VPN",
      ]);
      const matches = normalizeCollisionMatches(
        [
          {
            utterance_text: "Reset password",
            matched_skill_id: "agent-2",
            matched_skill_name: "Other",
            matched_utterance_text: "Reset password",
            similarity: 0.9,
          },
          {
            utterance_text: "Unlock account",
            matched_skill_id: "agent-2",
            matched_skill_name: "Other",
            matched_utterance_text: "Unlock account",
            similarity: 0.5,
          },
        ],
        context.data.utterances,
      );
      render(
        <OdysseyProvider>
          <ReviewUtterances
            context={context}
            collisionMatches={matches}
            hasCheckedCollisions
          />
        </OdysseyProvider>,
      );
      const table = screen.getByRole("table");
      const warning = screen.getByRole("alert");
      expect(screen.queryByText("All severities")).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Clear filters" }),
      ).not.toBeInTheDocument();
      expect(within(table).getAllByRole("row")).toHaveLength(4);
      fireEvent.click(screen.getByRole("button", { name: "Filters" }));
      fireEvent.click(
        await screen.findByRole("menuitem", { name: /Collision severity/ }),
      );
      expect(
        screen.queryByRole("radio", { name: "All severities" }),
      ).not.toBeInTheDocument();
      fireEvent.click(await screen.findByRole("radio", { name: filter }));
      await waitFor(() =>
        expect(
          within(table).getAllByRole("row", { hidden: true }),
        ).toHaveLength(2),
      );
      expect(within(table).getByText(expected)).toBeInTheDocument();
      expect(warning).toHaveTextContent(
        "1 utterance has high-severity collisions.",
      );
      expect(context.updateData).not.toHaveBeenCalled();
    },
  );

  it("requires a successful check flag before showing a clear result", () => {
    const context = makeContext(["Reset password"]);
    const collisionMatches = normalizeCollisionMatches(
      [],
      context.data.utterances,
    );
    const { rerender } = render(
      <OdysseyProvider>
        <ReviewUtterances
          context={context}
          collisionMatches={collisionMatches}
          hasCheckedCollisions={false}
        />
      </OdysseyProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Utterance collision needs to be performed",
    );
    expect(within(screen.getByRole("table")).getAllByText("-")[0]).toHaveStyle({
      textAlign: "center",
    });
    expect(
      within(screen.getByRole("table")).queryByText("No collision"),
    ).not.toBeInTheDocument();
    rerender(
      <OdysseyProvider>
        <ReviewUtterances
          context={context}
          collisionMatches={collisionMatches}
          hasCheckedCollisions
        />
      </OdysseyProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent("No conflicts");
    expect(
      within(screen.getByRole("table")).getByText("No collision"),
    ).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getAllByText("-")).toHaveLength(1);
    expect(
      screen.queryByText(/Utterance collision needs to be performed/),
    ).not.toBeInTheDocument();
  });

  it("counts affected utterances, not matches, and prioritizes unresolved high collisions", () => {
    const context = makeContext([
      "Reset password",
      "Unlock account",
      "Connect VPN",
      "New question",
    ]);
    const collisions = [
      {
        utterance_text: "Reset password",
        matched_skill_id: "agent-2",
        matched_skill_name: "Other agent",
        matched_utterance_text: "Reset password",
        similarity: 0.9,
      },
      {
        utterance_text: "Reset password",
        matched_skill_id: "agent-3",
        matched_skill_name: "Third agent",
        matched_utterance_text: "Reset my password",
        similarity: 0.95,
      },
      {
        utterance_text: "Unlock account",
        matched_skill_id: "agent-2",
        matched_skill_name: "Other agent",
        matched_utterance_text: "Unlock account",
        similarity: 0.85,
      },
      {
        utterance_text: "Connect VPN",
        matched_skill_id: "agent-2",
        matched_skill_name: "Other agent",
        matched_utterance_text: "Connect VPN",
        similarity: 0.5,
      },
    ];
    const collisionMatches = normalizeCollisionMatches(
      collisions,
      context.data.utterances.slice(0, 3),
    );
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={context}
          collisionMatches={collisionMatches}
          hasCheckedCollisions
        />
      </OdysseyProvider>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "2 utterances have high-severity collisions. Resolve all high-severity collisions before submitting this coworker skill for review.",
    );
    expect(
      screen.queryByText(/Utterance collision needs to be performed/),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Some utterances have medium-severity collisions/),
    ).not.toBeInTheDocument();
  });

  it("requires another check for changed utterances even after a successful check", () => {
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={makeContext(["New question"])}
          collisionMatches={{ "original question": [] }}
          hasCheckedCollisions
        />
      </OdysseyProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent(
      "Utterance collision needs to be performed",
    );
    expect(screen.queryByText("No conflicts")).not.toBeInTheDocument();
  });

  it("shows pending rows on direct review and returns to the utterance step without saving", () => {
    const context = makeContext(["Reset password"]);
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={context}
          collisionMatches={{}}
          hasCheckedCollisions={false}
        />
      </OdysseyProvider>,
    );
    expect(within(screen.getByRole("table")).getAllByText("-")[0]).toHaveStyle({
      textAlign: "center",
    });
    expect(
      within(screen.getByRole("table")).queryByText("No collision"),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Utterance collision needs to be performed and collisions need to be fixed before submitting the coworker skill for review",
    );
    expect(
      screen.queryByRole("button", { name: /expand/i }),
    ).not.toBeInTheDocument();
    const editButton = screen.getByRole("button", { name: "Edit utterances" });
    const heading = screen.getByRole("heading", {
      name: "Utterances (1)",
      level: 5,
    });
    expect(editButton).not.toHaveTextContent("Edit utterances");
    expect(editButton.querySelector("svg")).toBeInTheDocument();
    expect(heading.nextElementSibling).toBe(editButton);
    expect(heading.parentElement).toHaveStyle({ justifyContent: "flex-start" });
    fireEvent.click(editButton);
    expect(context.goToStep).toHaveBeenCalledWith("utterances");
    expect(context.updateData).not.toHaveBeenCalled();
  });

  it("shows medium severity and allows expansion only for collision rows", () => {
    const context = makeContext(["Reset password", "Unlock account"]);
    const matches = normalizeCollisionMatches(
      [
        {
          utterance_text: "Reset password",
          matched_skill_id: "agent-2",
          matched_skill_name: "Other agent",
          matched_utterance_text: "Reset my password",
          similarity: 0.55,
        },
      ],
      context.data.utterances,
    );
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={context}
          collisionMatches={matches}
          hasCheckedCollisions
        />
      </OdysseyProvider>,
    );
    expect(screen.getByText("Medium: 55%")).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: "Collision" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("columnheader", { name: "Created by" }),
    ).not.toBeInTheDocument();
    expect(screen.getAllByRole("columnheader")).toHaveLength(4);
    expect(
      screen.getByText(/Some utterances have medium-severity collisions/),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("button", { name: /expand/i })).toHaveLength(1);
    expect(
      screen.queryByRole("heading", { name: /Collisions with/ }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /expand/i }));
    expect(
      screen.getByRole("heading", { name: /Collisions with/ }).closest("td"),
    ).toHaveAttribute("colspan", "4");
    expect(screen.getByRole("link", { name: /^Other agent/ })).toHaveAttribute(
      "href",
      "/coworker-skills/agent-2",
    );
  });

  it("paginates read-only utterances without row editing or selection controls", () => {
    const context = makeContext(
      Array.from({ length: 12 }, (_, index) => `Question ${index + 1}`),
    );
    const matches = normalizeCollisionMatches([], context.data.utterances);
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={context}
          collisionMatches={matches}
          hasCheckedCollisions
        />
      </OdysseyProvider>,
    );
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(
      6,
    );
    for (const utterance of context.data.utterances.slice(0, 5)) {
      expect(screen.getByText(utterance)).toBeInTheDocument();
    }
    expect(screen.queryByText("Question 6")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /next page/i }));
    expect(screen.getByText("Question 6")).toBeInTheDocument();
    expect(screen.queryByText("Question 1")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /next page/i }));
    expect(screen.getByText("Question 12")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /next page/i })).toHaveAttribute(
      "aria-disabled",
      "true",
    );
    expect(
      screen.getByRole("searchbox", { name: /Search utterances/ }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("checkbox")).not.toBeInTheDocument();
    expect(
      within(screen.getByRole("table")).queryByRole("button"),
    ).not.toBeInTheDocument();
    fireEvent.doubleClick(screen.getByText("Question 12"));
    const pageSize = screen.getByRole("spinbutton", { name: "Rows per page" });
    fireEvent.change(pageSize, { target: { value: "12" } });
    fireEvent.keyDown(pageSize, { key: "Enter" });
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(
      13,
    );
    expect(screen.getByRole("spinbutton", { name: "Page" })).toHaveValue(1);
    expect(
      within(screen.getByRole("table")).queryByRole("textbox"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: /^Edit$|Delete|Add|Save|Check collisions/i,
      }),
    ).not.toBeInTheDocument();
    expect(context.updateData).not.toHaveBeenCalled();
  });

  it("searches all pages, resets pagination, and shows an empty result without changing the draft", async () => {
    const context = makeContext(
      Array.from({ length: 12 }, (_, index) => `Question ${index + 1}`),
    );
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={context}
          collisionMatches={{}}
          hasCheckedCollisions={false}
        />
      </OdysseyProvider>,
    );
    fireEvent.click(screen.getByRole("button", { name: /next page/i }));
    const search = screen.getByRole("searchbox", { name: /Search utterances/ });
    fireEvent.change(search, { target: { value: " QUESTION 12 " } });
    await waitFor(() =>
      expect(screen.getByText("Question 12")).toBeInTheDocument(),
    );
    expect(screen.queryByText("Question 6")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /previous page/i }),
    ).toHaveAttribute("aria-disabled", "true");
    fireEvent.change(search, { target: { value: "nothing matches" } });
    expect(await screen.findByText("No utterances found.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(
      "Utterance collision needs to be performed",
    );
    expect(context.updateData).not.toHaveBeenCalled();
  });

  it("does not claim an empty draft has passed collision checks", () => {
    render(
      <OdysseyProvider>
        <ReviewUtterances
          context={makeContext([])}
          collisionMatches={{}}
          hasCheckedCollisions={false}
        />
      </OdysseyProvider>,
    );
    expect(screen.queryByText("No conflicts")).not.toBeInTheDocument();
    expect(
      screen.getByText(/Utterance collision needs to be performed/),
    ).toBeInTheDocument();
  });

  it("hides the Collision column and its severity filter without hiding rows when showCollisionColumn is false", () => {
    render(
      <OdysseyProvider>
        <ReadOnlyUtterancesTable
          utterances={["Reset password", "Unlock account"]}
          collisionMatches={{}}
          hasCheckedCollisions={false}
          showCollisionColumn={false}
        />
      </OdysseyProvider>,
    );
    expect(
      screen.queryByRole("columnheader", { name: "Collision" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Filters" }),
    ).not.toBeInTheDocument();
    expect(screen.getByText("Reset password")).toBeInTheDocument();
    expect(screen.getByText("Unlock account")).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getAllByRole("row")).toHaveLength(
      3,
    );
  });
});
