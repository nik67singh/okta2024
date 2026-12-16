import { useEffect, useState } from "react";
import { http, HttpResponse } from "msw";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor } from "storybook/test";
import { resultText } from "./translations";
import { QuestionResults } from "./QuestionResults";
import { emptyQuestionFilters } from "./question-results-model";
import { questionRows } from "../../../../.storybook/fixtures";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { useCapabilityContext } from "@/providers/Capability";
// Marks the page once the access answer has arrived and succeeded. A play function can then wait
// for access to settle before it asserts anything that depends on it: the download button is
// disabled both while access loads and for a non-Super Admin, so asserting on the button alone
// would pass during loading and miss a missing role check.
function AccessSettled() {
  const { isLoading, error } = useCapabilityContext();
  const [settled, setSettled] = useState(false);
  useEffect(() => setSettled(!isLoading && !error), [isLoading, error]);
  return settled ? <span data-testid="access-settled" /> : null;
}
function Example({
  rows = questionRows,
  evalType,
}: {
  rows?: ExperimentResultRow[];
  evalType?: string;
}) {
  const [filters, setFilters] = useState(emptyQuestionFilters);
  return (
    <>
      <AccessSettled />
      <QuestionResults
        rows={rows}
        sessionId="story-session"
        evalType={evalType}
        filters={filters}
        onFiltersChange={setFilters}
      />
    </>
  );
}
const meta = {
  title: "Studio/Evaluation/QuestionResults",
  component: Example,
  parameters: { a11y: { test: "error" } },
} satisfies Meta<typeof Example>;
export default meta;
type Story = StoryObj<typeof meta>;
export const Populated: Story = {};
export const Empty: Story = { args: { rows: [] } };
export const MissingScores: Story = {
  args: { rows: [{ question: questionRows[0].question }] },
};
export const DownloadForSuperAdmin: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await page.findByTestId("access-settled");
    const download = await page.findByRole("button", {
      name: resultText("download"),
    });
    await expect(download).toHaveAttribute("aria-disabled", "false");
  },
};
// BTGAI-3954: the results export is for Super Admins only.
export const DownloadHiddenFromEveryoneElse: Story = {
  parameters: {
    msw: {
      handlers: {
        access: [
          http.get("/api/rbac/access", () =>
            HttpResponse.json({
              isSuperAdmin: false,
              email: "viewer@example.test",
              ownership: {},
            }),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    // Wait until access has loaded successfully, so the button is disabled because the user is
    // not a Super Admin and not simply because the answer has not arrived yet.
    await page.findByTestId("access-settled");
    const download = await page.findByRole("button", {
      name: resultText("download"),
    });
    await expect(download).toHaveAttribute("aria-disabled", "true");
  },
};
// Number of lines a cell's text actually occupies. Box height over line height would misread
// padded pills and buttons as two lines, so count the distinct line positions of the text itself.
const textLineCount = (element: Element) => {
  const tops = new Set<number>();
  const walker = element.ownerDocument.createTreeWalker(
    element,
    NodeFilter.SHOW_TEXT,
  );
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.textContent?.trim()) continue;
    const range = element.ownerDocument.createRange();
    range.selectNodeContents(node);
    for (const rect of Array.from(range.getClientRects()))
      tops.add(Math.round(rect.top / 4));
  }
  return tops.size;
};
// BTGAI-3912: every collapsed cell stays on one line, cut off with an ellipsis, the question
// included; the whole text is in the row's expanded area.
export const LongContent: Story = {
  args: {
    rows: [
      {
        ...questionRows[0],
        question: "A long question ".repeat(20),
        expected_skill: "Employee support and benefits coworker skill",
        routed_skill:
          "Employee payroll and expense reimbursement coworker skill",
        match: false,
        correctness_score: 0.2,
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const question = await page.findByRole("button", {
      name: /A long question/,
    });
    const row = question.closest("tr")!;
    for (const cell of Array.from(row.querySelectorAll("td"))) {
      await expect(textLineCount(cell)).toBeLessThanOrEqual(1);
    }
    // The question and the routing result are cut off, not wrapped.
    await expect(question.scrollWidth).toBeGreaterThan(question.clientWidth);
    // Found by its header: the expand control adds a column ahead of the data columns, so a fixed
    // index would point at a different cell (it once pointed at the question again).
    const headers = Array.from(
      row.closest("table")!.querySelectorAll("thead th"),
    );
    const routingIndex = headers.findIndex(
      (header) => header.textContent?.trim() === resultText("expectedActual"),
    );
    await expect(routingIndex).toBeGreaterThan(-1);
    const routing = row.children[routingIndex].firstElementChild as HTMLElement;
    await expect(routing).not.toBe(question);
    await expect(routing.scrollWidth).toBeGreaterThan(routing.clientWidth);
    await expect(textLineCount(routing)).toBe(1);
  },
};
// BTGAI-3658: the results have one horizontal scrollbar, the table's own, and nothing around the
// table scrolls. A wrapper used to scroll as well, so the results showed two scrollbars.
export const SingleScrollbar: Story = {
  // The table only overflows when it is narrower than its columns. A fixed width makes the story
  // exercise that case on any screen, instead of passing or failing with the window size.
  decorators: [
    (Story) => (
      <div style={{ width: 900 }}>
        <Story />
      </div>
    ),
  ],
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const section = await page.findByRole("region", {
      name: resultText("questionResults"),
    });
    await page.findAllByRole("row");
    const scrolls = (element: Element) => {
      const style = getComputedStyle(element);
      const scrollsX =
        ["auto", "scroll"].includes(style.overflowX) &&
        element.scrollWidth > element.clientWidth + 1;
      const scrollsY =
        ["auto", "scroll"].includes(style.overflowY) &&
        element.scrollHeight > element.clientHeight + 1;
      return scrollsX || scrollsY;
    };
    await waitFor(() => {
      const scrolling = [section, ...section.querySelectorAll("*")].filter(
        scrolls,
      );
      expect(scrolling).toHaveLength(1);
      expect(scrolling[0].querySelector("table")).not.toBeNull();
    });
  },
};
// BTGAI-3912: the expanded row shows the whole question and every value the table shortens.
export const ExpandedRow: Story = {
  args: {
    rows: [
      {
        ...questionRows[0],
        question: "A long question ".repeat(20),
        routed_skill:
          "Employee payroll and expense reimbursement coworker skill",
        match: false,
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const question = await page.findByRole("button", {
      name: /A long question/,
    });
    const row = question.closest("tr")!;
    await userEvent.click(within(row).getByRole("button", { name: /expand/i }));
    const label = await page.findByText("Question", { selector: "dt" });
    const value = label.nextElementSibling as HTMLElement;
    await expect(value).toHaveTextContent("A long question ".repeat(20).trim());
    // Shown in full: nothing is cut off, and it wraps within the visible table instead of running
    // off to the right when the columns are wider than the page.
    await expect(value.scrollWidth).toBeLessThanOrEqual(value.clientWidth + 1);
    const scroller = row.closest("section") as HTMLElement;
    await expect(value.getBoundingClientRect().right).toBeLessThanOrEqual(
      scroller.getBoundingClientRect().right + 1,
    );
    // Columns still line up under their headers with the row open.
    const headers = Array.from(
      row.closest("table")!.querySelectorAll("thead th"),
    );
    for (const [i, header] of headers.entries()) {
      await expect(
        Math.abs(
          header.getBoundingClientRect().left -
            row.children[i].getBoundingClientRect().left,
        ),
      ).toBeLessThanOrEqual(2);
    }
  },
};
// BTGAI-3802: the HITL column shows what a paused run asked a person, and a dash for a run that
// went through to the end.
const longPrompt =
  "Which environment should I deploy this to, and do you want me to notify the on-call engineer once it is finished?";
const hitlRows: ExperimentResultRow[] = [
  {
    ...questionRows[0],
    question: "Paused with a short question",
    hitl_interrupted: true,
    hitl_response: "Which environment?",
  },
  {
    ...questionRows[0],
    question: "Paused with a long question",
    hitl_interrupted: true,
    hitl_response: longPrompt,
  },
  {
    ...questionRows[0],
    question: "Ran to completion",
    hitl_interrupted: false,
    hitl_response: "",
  },
];
const hitlCell = (page: ReturnType<typeof within>, question: string) => {
  const row = page
    .getByRole("button", { name: question })
    .closest("tr") as HTMLTableRowElement;
  const headers = Array.from(
    (row.closest("table") as HTMLTableElement).querySelectorAll("thead th"),
  ) as HTMLElement[];
  const column = headers.findIndex((h) => h.textContent?.trim() === "HITL");
  return { column, cell: row.children[column] as HTMLElement };
};
export const HitlColumn: Story = {
  args: { rows: hitlRows },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await page.findByRole("button", { name: "Paused with a short question" });
    const short = hitlCell(page, "Paused with a short question");
    await expect(short.column).toBeGreaterThanOrEqual(0);
    // A short prompt is shown whole, with nothing to expand.
    await expect(short.cell).toHaveTextContent("Which environment?");
    await expect(within(short.cell).queryByRole("button")).toBeNull();
    // A run that completed shows a dash.
    await expect(hitlCell(page, "Ran to completion").cell).toHaveTextContent(
      /^-$/,
    );
    // A long prompt is cut off to one line like the question, with no toggle (BTGAI-3538); all of
    // it is on hover, in the row's detail and in the drawer.
    const long = hitlCell(page, "Paused with a long question");
    await expect(long.cell).toHaveTextContent(longPrompt);
    await expect(within(long.cell).queryByRole("button")).toBeNull();
    await expect(long.cell.getBoundingClientRect().height).toBeLessThan(
      short.cell.getBoundingClientRect().height * 2,
    );
  },
};
// BTGAI-3538: the question stays in view while the other columns scroll past it.
export const PinnedQuestion: Story = {
  args: { rows: hitlRows },
  // The table only overflows when it is narrower than its columns. A fixed width makes the story
  // scroll sideways on any screen, instead of passing or failing with the window size.
  decorators: [
    (Story) => (
      <div style={{ width: 900 }}>
        <Story />
      </div>
    ),
  ],
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const link = await page.findByRole("button", {
      name: "Paused with a short question",
    });
    const table = link.closest("table") as HTMLTableElement;
    const scroller = table.closest(".MuiTableContainer-root") as HTMLElement;
    await expect(scroller.scrollWidth).toBeGreaterThan(scroller.clientWidth);
    const header = Array.from(table.querySelectorAll("thead th")).find((th) =>
      /^Question/.test(th.textContent?.trim() ?? ""),
    ) as HTMLElement;
    const before = header.getBoundingClientRect().left;
    scroller.scrollLeft = scroller.scrollWidth;
    await new Promise((resolve) => setTimeout(resolve, 100));
    const left = scroller.getBoundingClientRect().left;
    // Scrolled all the way right, the question header and cell sit at the container's left edge.
    await expect(
      Math.abs(header.getBoundingClientRect().left - left),
    ).toBeLessThanOrEqual(2);
    await expect(header.getBoundingClientRect().left).toBeLessThan(before);
    await expect(
      Math.abs(
        (link.closest("td") as HTMLElement).getBoundingClientRect().left - left,
      ),
    ).toBeLessThanOrEqual(2);
  },
};
// BTGAI-3309: the question detail drawer, with the retrieved documents and a long answer.
const drawerRow: ExperimentResultRow = {
  ...questionRows[0],
  question: "Does Okta require vendors to report on their carbon footprint?",
  agent_answer: `${"Okta requires compliance with environmental laws, but disclosure of carbon data is encouraged. ".repeat(6)}End of answer.`,
  reference_answer:
    "I do not have documented guidance on vendor carbon reporting outside of event-related guidance.",
  correctness_reason:
    "1. User's goal: understand vendor reporting.\n2. Reference answer: no documented guidance.\n3. Retrieved context supports the claims.",
  thread_id: "3f9c2a64-7d1e-4b0a-9a55-2c1d8e6f7a10",
  kendra_context: {
    context_text: "retrieved",
    source_docs: [
      {
        title: "Sustainability policy",
        uri: "https://example.test/policy",
        excerpt: "Vendors should...",
      },
      {
        title: "Sustainability policy",
        uri: "https://example.test/policy",
        excerpt: "Targets are...",
      },
      {
        title: "Events guide",
        uri: "https://example.test/events",
        excerpt: "Event waste...",
      },
    ],
  },
};
export const QuestionDrawer: Story = {
  args: { rows: [drawerRow] },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("button", { name: /Does Okta require vendors/ }),
    );
    const dialog = await page.findByRole("dialog", {
      name: /^Question #1 · Does Okta require vendors/,
    });
    await expect(within(dialog).getByText("Passed")).toBeVisible();
    await expect(
      within(dialog).getByRole("button", {
        name: "Retrieved Context (2 documents)",
      }),
    ).toBeVisible();
    // The long answer is cut off, and the three reasons start collapsed.
    const answer = within(dialog).getByRole("region", {
      name: "Coworker skill answer",
    });
    await expect(answer).not.toHaveTextContent("End of answer.");
    await userEvent.click(
      within(answer).getByRole("button", { name: "View all" }),
    );
    await expect(answer).toHaveTextContent("End of answer.");
    for (const name of [
      /^Correctness reason/,
      "Hallucination reason",
      /^Retrieved Context \(/,
    ]) {
      await expect(
        within(dialog).getByRole("button", { name }),
      ).toHaveAttribute("aria-expanded", "false");
    }
    // Opening the retrieved context lists each document once with its excerpts under it.
    await userEvent.click(
      within(dialog).getByRole("button", { name: /^Retrieved Context \(/ }),
    );
    const items = within(
      await within(dialog).findByRole("list", { name: "Retrieved Context" }),
    ).getAllByRole("listitem");
    await expect(items).toHaveLength(2);
    // Nothing runs off the side of the drawer.
    const body = dialog.querySelector("[tabindex='0']") as HTMLElement;
    await expect(body.scrollWidth).toBeLessThanOrEqual(body.clientWidth + 1);
  },
};
// BTGAI-3335: the two reasons as checklists, each item with an icon and a word for its verdict.
export const QuestionDrawerChecklist: Story = {
  args: {
    rows: [
      {
        ...drawerRow,
        correctness_checklist: [
          { label: "States the user's goal", status: "info" },
          {
            label: "Escalation path matches the reference",
            status: "pass",
            note: "Both route to the People team.",
          },
          {
            label: "Offers to open a case",
            status: "fail",
            note: "The answer never mentions raising a complaint.",
          },
        ],
        hallucination_checklist: [
          { label: "Vendors should report emissions", status: "pass" },
          { label: "Reporting is due within two days", status: "fail" },
        ],
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("button", { name: /Does Okta require vendors/ }),
    );
    const dialog = await page.findByRole("dialog");
    await userEvent.click(
      within(dialog).getByRole("button", { name: /^Correctness reason/ }),
    );
    await userEvent.click(
      within(dialog).getByRole("button", { name: "Hallucination reason" }),
    );
    const correctness = within(dialog).getByRole("list", {
      name: "Correctness checklist",
    });
    await expect(within(correctness).getAllByRole("listitem")).toHaveLength(3);
    await expect(
      within(correctness).getByText("Not met", { exact: false }),
    ).toBeVisible();
    const claims = within(dialog).getByRole("list", {
      name: "Hallucination checklist",
    });
    await expect(
      within(claims).getByText("Not supported", { exact: false }),
    ).toBeVisible();
    // The evaluator's own text is still one click away.
    await expect(
      within(dialog).getAllByRole("button", { name: "Full reasoning" }),
    ).toHaveLength(2);
  },
};
// The answer cards stack when the drawer is narrow. The drawer is portaled out of the table, so this
// follows the drawer's own width (a container query), not the window's.
export const QuestionDrawerNarrow: Story = {
  args: { rows: [drawerRow] },
  // The drawer is width: min(720px, 96vw). Narrowing it directly makes the story deterministic,
  // instead of depending on the size of the window the story runs in.
  decorators: [
    (Story) => (
      <>
        <style>{".MuiDrawer-paper { width: 500px !important; }"}</style>
        <Story />
      </>
    ),
  ],
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("button", { name: /Does Okta require vendors/ }),
    );
    const dialog = await page.findByRole("dialog");
    const agent = within(dialog).getByRole("region", {
      name: "Coworker skill answer",
    });
    const reference = within(dialog).getByRole("region", {
      name: "Reference answer",
    });
    // One column: the reference card sits below the agent card, not beside it.
    await expect(reference.getBoundingClientRect().top).toBeGreaterThanOrEqual(
      agent.getBoundingClientRect().bottom - 1,
    );
  },
};
// A failed or timed-out question keeps its error message in the drawer.
export const QuestionDrawerError: Story = {
  args: {
    rows: [
      {
        ...questionRows[0],
        question: "Which environment should I deploy to?",
        agent_answer: "",
        match: null,
        correctness_score: null,
        hallucination_score: null,
        error: "Request timed out after 120s",
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("button", {
        name: /Which environment should I deploy/,
      }),
    );
    const dialog = await page.findByRole("dialog");
    await expect(
      within(dialog).getByRole("region", { name: "Error" }),
    ).toHaveTextContent("Request timed out after 120s");
  },
};
export const QuestionDrawerHitl: Story = {
  args: {
    evalType: "hitl_2turn",
    rows: [
      {
        ...questionRows[0],
        question: "Could you process the referral payment?",
        agent_answer: "",
        reference_answer: "",
        hitl_interrupted: true,
        hitl_turn: 1,
        turn2_hitl_type: "tool_approval",
        followup_message: "Go ahead",
        hitl_response: "Approve the referral payment?",
        citations: [
          {
            title: "Referral program guide",
            uri: "https://example.test/guide",
          },
        ],
        kendra_context: {
          source_docs: [
            {
              title: "Referral program guide",
              uri: "https://example.test/guide",
            },
            {
              title: "Employee handbook",
              uri: "https://example.test/handbook",
            },
          ],
        },
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await userEvent.click(
      await page.findByRole("button", {
        name: /Could you process the referral/,
      }),
    );
    const dialog = await page.findByRole("dialog", { name: /^Question #1/ });
    await expect(
      within(dialog).getByText("Passed · Gate reached"),
    ).toBeVisible();
    await expect(
      within(dialog).getByRole("region", { name: "Turn 2 · User follow-up" }),
    ).toHaveTextContent("Go ahead");
    // The approval prompt replaces the score reasons, and the retrieved context lists its sources.
    await expect(
      within(dialog).getByRole("button", { name: "Recorded approval prompt" }),
    ).toBeVisible();
    await userEvent.click(
      within(dialog).getByRole("button", { name: /^Retrieved context · / }),
    );
    await expect(
      await within(dialog).findByRole("link", {
        name: /^\[2\] Employee handbook/,
      }),
    ).toBeVisible();
  },
};
export const DetailDrawer: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const question = await page.findByRole("button", {
      name: questionRows[0].question,
    });
    await userEvent.click(question);
    await expect(await page.findByRole("dialog")).toBeVisible();
  },
};
export const KeyboardDismissal: Story = {
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    const question = await page.findByRole("button", {
      name: questionRows[0].question,
    });
    question.focus();
    await userEvent.keyboard("{Enter}");
    await expect(await page.findByRole("dialog")).toBeVisible();
    await userEvent.keyboard("{Escape}");
    await expect(question).toHaveFocus();
  },
};
export const LongAnswer: Story = {
  args: {
    rows: [
      {
        ...questionRows[0],
        agent_answer: `${questionRows[0].agent_answer}\n\n`.repeat(40),
      },
    ],
  },
  play: DetailDrawer.play,
};
export const MissingDetail: Story = {
  ...MissingScores,
  play: DetailDrawer.play,
};
export const Filtering: Story = {
  args: {
    rows: [
      questionRows[0],
      {
        ...questionRows[0],
        question: "Where is my invoice?",
        routed_skill: "Finance",
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const page = within(canvasElement.ownerDocument.body);
    await page.findByRole("button", { name: "Where is my invoice?" });
    await userEvent.click(page.getByRole("button", { name: "Filters" }));
    await userEvent.click(
      await page.findByRole("menuitem", {
        name: new RegExp(`^${resultText("actual")}`),
      }),
    );
    await userEvent.click(await page.findByRole("radio", { name: "Finance" }));
    await userEvent.keyboard("{Escape}{Escape}");
    await waitFor(() =>
      expect(
        page.queryByRole("button", { name: questionRows[0].question }),
      ).not.toBeInTheDocument(),
    );
    await expect(
      page.getByRole("button", { name: "Where is my invoice?" }),
    ).toBeVisible();
    await userEvent.click(page.getByRole("button", { name: "Clear filters" }));
    await expect(
      await page.findByRole("button", { name: questionRows[0].question }),
    ).toBeVisible();
  },
};
