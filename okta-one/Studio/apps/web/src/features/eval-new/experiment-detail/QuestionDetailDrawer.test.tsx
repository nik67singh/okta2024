import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import type { ExperimentResultRow } from "@/lib/studioApi/eval-datasets";
import { QuestionDetailDrawer } from "./QuestionDetailDrawer";

const mockToast = { success: jest.fn(), error: jest.fn() };
jest.mock("@/components/ui/toast", () => ({
  toast: {
    success: (...args: unknown[]) => mockToast.success(...args),
    error: (...args: unknown[]) => mockToast.error(...args),
  },
}));

const longAnswer = `${"The answer is long. ".repeat(30)}End.`;
const row = (overrides: Partial<ExperimentResultRow> = {}) =>
  ({
    question: "Does Okta require vendors to report on carbon?",
    expected_skill: "ssp-procurement-assistant",
    routed_skill: "ssp-procurement-assistant",
    match: true,
    agent_answer: longAnswer,
    reference_answer: "Short reference.",
    correctness_score: 1,
    hallucination_score: 1,
    correctness_reason: "1. Goal\n2. Reference\n3. Context",
    hallucination_reason: "All claims supported.",
    thread_id: "thread-123",
    kendra_context: {
      source_docs: [
        { title: "Policy A", uri: "https://example.test/a", excerpt: "First" },
        { title: "Policy A", uri: "https://example.test/a", excerpt: "Second" },
        { title: "Policy B", uri: "https://example.test/b", excerpt: "Third" },
      ],
    },
    ...overrides,
  }) as ExperimentResultRow;

const onClose = jest.fn();
const open = (
  value: ExperimentResultRow | null,
  index = 0,
  evalType: string | null = "routing_quality",
) =>
  render(
    <OdysseyProvider>
      <QuestionDetailDrawer
        index={index}
        row={value}
        experimentName="routing-eval-1"
        evalType={evalType}
        onClose={onClose}
      />
    </OdysseyProvider>,
  );

// jsdom exposes navigator.clipboard as a getter, so it has to be redefined, not assigned. It is
// set after userEvent.setup(), which installs its own clipboard stub.
function setClipboard(writeText: (text: string) => Promise<unknown>) {
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText },
  });
}

let written: string[] = [];
beforeEach(() => {
  written = [];
  mockToast.success.mockClear();
  mockToast.error.mockClear();
  onClose.mockClear();
  setClipboard(jest.fn(async (text: string) => written.push(text)));
});

it("is named after the question's number and text, with a status badge", () => {
  open(row(), 2);

  const dialog = screen.getByRole("dialog", {
    name: /^Question #3 · Does Okta require vendors/,
  });
  // The same label the question table uses.
  expect(within(dialog).getByText("Passed")).toBeVisible();
});

it("shows a failed question with the reason it failed", () => {
  open(row({ match: false }));

  expect(screen.getByText("Failed")).toBeVisible();
  expect(
    screen.getByText("This question did not pass: misrouted."),
  ).toBeVisible();
});

it("shows the thread and the coworker skill the question is for, without expanding anything", () => {
  open(row());

  expect(screen.getByText("Thread ID").nextElementSibling).toHaveTextContent(
    "thread-123",
  );
  expect(
    screen.getByText("Eval ID/Title").nextElementSibling,
  ).toHaveTextContent("Coworker skill · ssp-procurement-assistant");
});

it("cuts a long answer to a preview and shows all of it on View all", async () => {
  const user = userEvent.setup();
  open(row());
  const card = screen.getByRole("region", { name: "Coworker skill answer" });
  expect(card).not.toHaveTextContent("End.");

  const toggle = within(card).getByRole("button", { name: "View all" });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  await user.click(toggle);

  expect(card).toHaveTextContent("End.");
  expect(
    within(card).getByRole("button", { name: "View less" }),
  ).toHaveAttribute("aria-expanded", "true");
});

it("leaves a short answer whole, with nothing to expand", () => {
  open(row());
  const card = screen.getByRole("region", { name: "Reference answer" });

  expect(card).toHaveTextContent("Short reference.");
  expect(within(card).queryByRole("button", { name: /View/ })).toBeNull();
});

it("says Not recorded for an answer that is missing", () => {
  open(row({ agent_answer: "" }));

  expect(
    within(
      screen.getByRole("region", { name: "Coworker skill answer" }),
    ).getByText("Not recorded"),
  ).toBeVisible();
});

it("keeps the three reasons collapsed until asked, with the score in the first header", async () => {
  const user = userEvent.setup();
  open(row({ correctness_score: 0.8 }));

  const correctness = screen.getByRole("button", {
    name: "Correctness reason (Score: 80%)",
  });
  expect(correctness).toHaveAttribute("aria-expanded", "false");
  expect(
    screen.getByRole("button", {
      name: "Retrieved Context (2 documents)",
    }),
  ).toHaveAttribute("aria-expanded", "false");

  await user.click(correctness);
  expect(correctness).toHaveAttribute("aria-expanded", "true");
});

it("lists each document once with its excerpts nested beneath it, so a claim can be traced", async () => {
  const user = userEvent.setup();
  open(row());
  await user.click(
    screen.getByRole("button", { name: /^Retrieved Context \(/ }),
  );

  const list = screen.getByRole("list", { name: "Retrieved Context" });
  const items = within(list).getAllByRole("listitem");
  expect(items).toHaveLength(2);
  expect(
    within(items[0]).getByRole("link", { name: /^Policy A/ }),
  ).toHaveAttribute("href", "https://example.test/a");
  expect(items[0]).toHaveTextContent("First");
  expect(items[0]).toHaveTextContent("Second");
});

it("copies the thread id and confirms it", async () => {
  const user = userEvent.setup();
  setClipboard(jest.fn(async (text: string) => written.push(text)));
  open(row());

  await user.click(screen.getByRole("button", { name: "Copy thread ID" }));

  expect(written).toEqual(["thread-123"]);
  expect(mockToast.success).toHaveBeenCalledWith("Copied to clipboard");
});

it("says so when the thread id was not recorded, instead of offering to copy nothing", () => {
  open(row({ thread_id: null }));

  expect(screen.queryByRole("button", { name: "Copy thread ID" })).toBeNull();
});

it("copies the whole drawer as text", async () => {
  const user = userEvent.setup();
  setClipboard(jest.fn(async (text: string) => written.push(text)));
  open(row());

  await user.click(screen.getByRole("button", { name: "Copy all details" }));

  expect(written[0]).toContain("Question #1 · Does Okta require vendors");
  expect(written[0]).toContain("Thread ID: thread-123");
  expect(written[0]).toContain("Experiment: routing-eval-1");
  expect(written[0]).toContain("- Policy A (https://example.test/a)");
  expect(mockToast.success).toHaveBeenCalledWith("Details copied");
});

it("tells the user when copying is blocked", async () => {
  const user = userEvent.setup();
  setClipboard(jest.fn().mockRejectedValue(new Error("blocked")));
  open(row());

  await user.click(screen.getByRole("button", { name: "Copy all details" }));

  expect(mockToast.error).toHaveBeenCalledWith(
    "Could not copy. Select the text and copy it yourself.",
  );
});

it("uses the HITL layout for a run that paused on a gate", () => {
  open(
    row({
      hitl_interrupted: true,
      hitl_turn: 1,
      turn2_hitl_type: "tool_approval",
      followup_message: "Go ahead",
      reference_answer: "",
    }),
    0,
    "hitl_2turn",
  );

  expect(screen.getByText("Passed · Gate reached")).toBeVisible();
  expect(screen.getByText("Turn 1")).toBeVisible();
  expect(screen.getByText("Approval")).toBeVisible();
  expect(
    screen.getByRole("region", { name: "Turn 2 · User follow-up" }),
  ).toHaveTextContent("Go ahead");
  expect(screen.queryByRole("region", { name: "Reference answer" })).toBeNull();
  expect(screen.getByText("routing-eval-1")).toBeVisible();
});

it("closes from the footer", async () => {
  const user = userEvent.setup();
  open(row());

  await user.click(
    within(screen.getByRole("dialog"))
      .getAllByRole("button", { name: "Close" })
      .at(-1)!,
  );

  expect(onClose).toHaveBeenCalled();
});

it("renders nothing while no question is selected", () => {
  open(null);

  expect(screen.queryByRole("dialog")).toBeNull();
});

describe("2-turn run", () => {
  const hitl = (overrides: Partial<ExperimentResultRow> = {}) =>
    row({
      hitl_interrupted: true,
      hitl_turn: 1,
      turn2_hitl_type: "tool_approval",
      followup_message: "Go ahead",
      hitl_response: "Approve the referral payment?",
      citations: [{ title: "Referral guide", uri: "https://example.test/g" }],
      ...overrides,
    });

  it("shows the recorded approval prompt in place of the score reasons", () => {
    open(hitl(), 0, "hitl_2turn");

    expect(
      screen.getByRole("button", { name: "Recorded approval prompt" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("button", { name: /^Correctness reason/ }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Hallucination reason" }),
    ).toBeNull();
  });

  it("lists the citations and the numbered source documents as links", async () => {
    const user = userEvent.setup();
    open(hitl(), 0, "hitl_2turn");
    await user.click(
      screen.getByRole("button", { name: /^Retrieved context · / }),
    );

    expect(
      screen.getByRole("link", { name: /^Referral guide/ }),
    ).toHaveAttribute("href", "https://example.test/g");
    expect(
      screen.getByRole("link", { name: /^\[1\] Policy A/ }),
    ).toHaveAttribute("href", "https://example.test/a");
    expect(screen.getByRole("link", { name: /^\[2\] Policy B/ })).toBeVisible();
  });

  it("says Not recorded where the run kept no citations", async () => {
    const user = userEvent.setup();
    open(hitl({ citations: null }), 0, "hitl_2turn");
    await user.click(
      screen.getByRole("button", { name: /^Retrieved context · / }),
    );

    expect(
      within(screen.getByRole("region", { name: "Citations" })).getByText(
        "Not recorded",
      ),
    ).toBeVisible();
  });
});

describe("long reasons", () => {
  const longReason = `${"1. A step of the evaluator's reasoning. ".repeat(20)}Final point.`;

  it("cuts a long reason off with View More, and shows all of it on request", async () => {
    const user = userEvent.setup();
    open(row({ correctness_reason: longReason }));
    await user.click(
      screen.getByRole("button", { name: /^Correctness reason/ }),
    );

    const toggle = screen.getByRole("button", { name: "View More" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByText(/Final point\./)).toBeNull();

    await user.click(toggle);

    expect(screen.getByText(/Final point\./)).toBeVisible();
    expect(screen.getByRole("button", { name: "View less" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });

  it("leaves a short reason whole, with nothing to expand", async () => {
    const user = userEvent.setup();
    open(row());
    await user.click(
      screen.getByRole("button", { name: /^Correctness reason/ }),
    );

    expect(screen.getByText(/1\. Goal/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "View More" })).toBeNull();
  });
});

describe("reasoning as a checklist", () => {
  const withChecklist = (overrides: Partial<ExperimentResultRow> = {}) =>
    row({
      correctness_reason: "1. Goal\n2. Reference\n3. Context",
      correctness_checklist: [
        {
          label: "Escalation path matches",
          status: "pass",
          note: "Both route to the People team.",
        },
        { label: "Offers to open a case", status: "fail" },
      ],
      hallucination_checklist: [
        { label: "The policy allows remote work", status: "pass" },
        { label: "Approval takes two days", status: "fail" },
      ],
      ...overrides,
    });

  it("lists each criterion with an icon and a word for its verdict, not colour alone", async () => {
    const user = userEvent.setup();
    open(withChecklist());
    await user.click(
      screen.getByRole("button", { name: /^Correctness reason/ }),
    );

    const list = screen.getByRole("list", { name: "Correctness checklist" });
    const [met, notMet] = within(list).getAllByRole("listitem");
    expect(met).toHaveTextContent("Met · Escalation path matches");
    expect(met).toHaveTextContent("Both route to the People team.");
    expect(notMet).toHaveTextContent("Not met · Offers to open a case");
    // The icon is decoration: the word beside it is what carries the verdict.
    expect(met.querySelector("[aria-hidden='true'] svg")).not.toBeNull();
  });

  it("words hallucination items as supported or not supported claims", async () => {
    const user = userEvent.setup();
    open(withChecklist());
    await user.click(
      screen.getByRole("button", { name: "Hallucination reason" }),
    );

    const list = screen.getByRole("list", { name: "Hallucination checklist" });
    expect(within(list).getAllByRole("listitem")[0]).toHaveTextContent(
      "Supported · The policy allows",
    );
    expect(within(list).getAllByRole("listitem")[1]).toHaveTextContent(
      "Not supported · Approval takes",
    );
  });

  it("keeps the evaluator's full text one click away and says the list is built from it", async () => {
    const user = userEvent.setup();
    open(withChecklist());
    await user.click(
      screen.getByRole("button", { name: /^Correctness reason/ }),
    );

    expect(
      screen.getAllByText(
        "Built from the evaluator's written reasoning; the full text is below.",
      )[0],
    ).toBeVisible();
    await user.click(
      screen.getAllByRole("button", { name: "Full reasoning" })[0],
    );
    expect(screen.getByText(/1\. Goal/)).toBeVisible();
  });

  it("falls back to the plain text when there is no checklist", async () => {
    const user = userEvent.setup();
    open(withChecklist({ correctness_checklist: null }));
    await user.click(
      screen.getByRole("button", { name: /^Correctness reason/ }),
    );

    expect(
      screen.queryByRole("list", { name: "Correctness checklist" }),
    ).toBeNull();
    expect(screen.getByText(/1\. Goal/)).toBeVisible();
  });

  it("says Not recorded when there is neither a checklist nor text", async () => {
    const user = userEvent.setup();
    open(
      withChecklist({ correctness_checklist: null, correctness_reason: "" }),
    );
    await user.click(
      screen.getByRole("button", { name: /^Correctness reason/ }),
    );

    expect(screen.getAllByText("Not recorded").length).toBeGreaterThan(0);
  });
});

describe("which layout a run gets", () => {
  const withFollowUp = row({
    followup_message: "Go ahead",
    turn2_hitl_type: "tool_approval",
    hitl_interrupted: true,
    hitl_turn: 1,
  });

  it("gives an ordinary run the ordinary layout even if its dataset carries a follow-up", () => {
    open(withFollowUp, 0, "routing_quality");

    expect(
      screen.getByRole("region", { name: "Reference answer" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("region", { name: "Turn 2 · User follow-up" }),
    ).toBeNull();
    expect(screen.getByText("Thread ID")).toBeVisible();
    expect(
      screen.getByRole("button", { name: /^Correctness reason/ }),
    ).toBeVisible();
  });

  it("gives a 2-turn run the 2-turn layout", () => {
    open(withFollowUp, 0, "hitl_2turn");

    expect(
      screen.getByRole("region", { name: "Turn 2 · User follow-up" }),
    ).toBeVisible();
    expect(
      screen.queryByRole("region", { name: "Reference answer" }),
    ).toBeNull();
  });
});

describe("a question that ended in an error", () => {
  it("shows the error message, not only the generic failure summary", () => {
    open(row({ error: "Request timed out after 120s", match: null }));

    const section = screen.getByRole("region", { name: "Error" });
    expect(section).toHaveTextContent("Request timed out after 120s");
  });

  it("shows no error section when there is none", () => {
    open(row());

    expect(screen.queryByRole("region", { name: "Error" })).toBeNull();
  });
});

describe("Copy all details follows the layout the drawer shows", () => {
  const twoTurn = row({
    hitl_interrupted: true,
    hitl_turn: 1,
    turn2_hitl_type: "tool_approval",
    followup_message: "Go ahead",
    hitl_response: "Approve the referral payment?",
  });

  it("copies the approval prompt, not score reasons, for a 2-turn run", async () => {
    const user = userEvent.setup();
    setClipboard(jest.fn(async (text: string) => written.push(text)));
    open(twoTurn, 0, "hitl_2turn");

    await user.click(screen.getByRole("button", { name: "Copy all details" }));

    expect(written[0]).toContain(
      "Recorded approval prompt: Approve the referral payment?",
    );
    expect(written[0]).not.toContain("Correctness reason");
  });

  it("copies the score reasons, not an approval prompt, for an ordinary run", async () => {
    const user = userEvent.setup();
    setClipboard(jest.fn(async (text: string) => written.push(text)));
    open(twoTurn, 0, "routing_quality");

    await user.click(screen.getByRole("button", { name: "Copy all details" }));

    expect(written[0]).toContain("Correctness reason:");
    expect(written[0]).not.toContain("Recorded approval prompt");
  });
});
