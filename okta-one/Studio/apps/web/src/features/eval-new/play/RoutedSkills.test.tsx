import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { Conversation, type Message } from "@okta-one/conversation";

// The routed-skills chip (BTGAI-3924) is rendered by the shared conversation library. These tests
// use the real Conversation, unlike PlayWithAgents.test.tsx, which replaces it with a stand-in.
// react-markdown is ESM-only and not what is under test. Two of the library's own files import it, so
// they are stubbed by their repository path, which holds wherever node_modules is installed.
jest.mock(
  "../../../../../../../npm_libs/conversation/src/components/Conversation/components/Response/MarkdownRenderer",
  () => ({
    MarkdownRenderer: ({ children }: { children: string }) => <p>{children}</p>,
  }),
);
jest.mock(
  "../../../../../../../npm_libs/conversation/src/components/Stream",
  () => ({
    Stream: () => null,
  }),
);

const aiMessage = (overrides: Partial<Message> = {}): Message => ({
  id: "ai-1",
  role: "ai",
  content: "Here is the answer.",
  timestamp: "2026-01-01T00:00:01Z",
  ...overrides,
});

const renderConversation = (
  messages: Message[],
  props: { showRoutedSkill?: boolean } = { showRoutedSkill: true },
) =>
  render(
    <OdysseyProvider>
      <Conversation
        thread={{ id: "t1", title: "Test", messages }}
        onFeedbackSubmit={jest.fn()}
        {...props}
      />
    </OdysseyProvider>,
  );

const chip = (name: RegExp | string) => screen.getByLabelText(name);

describe("a response routed to one skill", () => {
  it("shows the skill name with a singular label, no count and no tooltip", () => {
    renderConversation([aiMessage({ routed_skills: ["Benefits advisor"] })]);

    expect(screen.getByText("Routed coworker skill")).toBeVisible();
    expect(screen.getByText("Benefits advisor")).toBeVisible();
    expect(screen.queryByText(/^\+\d+$/)).toBeNull();
  });

  it("falls back to the single routed_skill of a response saved before the list existed", () => {
    renderConversation([aiMessage({ routed_skill: "Expense Expert" })]);

    expect(screen.getByText("Routed coworker skill")).toBeVisible();
    expect(screen.getByText("Expense Expert")).toBeVisible();
  });
});

describe("a response routed to several skills", () => {
  it("summarizes two skills using the first name and a count", () => {
    renderConversation([aiMessage({ routed_skills: ["Pops", "Expense"] })]);

    expect(screen.getByText("Routed coworker skill")).toBeVisible();
    expect(screen.getByText("Pops +1")).toBeVisible();
  });

  it("summarizes three skills using the first name and a count", () => {
    renderConversation([aiMessage({ routed_skills: ["A", "B", "C"] })]);

    expect(screen.getByText("A +2")).toBeVisible();
  });

  it.each([
    [4, "+3"],
    [5, "+4"],
    [11, "+10"],
  ])(
    "shows the first name and the rest as a count (%i skills -> %s)",
    (total, count) => {
      const skills = Array.from({ length: total }, (_, i) => `Skill ${i + 1}`);
      renderConversation([aiMessage({ routed_skills: skills })]);

      expect(screen.getByText(`Skill 1 ${count}`)).toBeVisible();
      expect(screen.queryByText("Skill 2")).toBeNull();
    },
  );

  it("keeps the primary skill first", () => {
    renderConversation([
      aiMessage({
        routed_skill: "Primary",
        routed_skills: ["Primary", "Second", "Third", "Fourth"],
      }),
    ]);

    expect(screen.getByText("Primary +3")).toBeVisible();
  });

  it("counts every routed skill supplied by the API", () => {
    renderConversation([
      aiMessage({
        routed_skills: ["Pops", "Pops", " ", "", "Expense", "Pops"],
      }),
    ]);

    expect(screen.getByText("Routed coworker skill")).toBeVisible();
    expect(screen.getByText("Pops +5")).toBeVisible();
  });

  it("falls back to routed_skill when the list is empty", () => {
    renderConversation([
      aiMessage({ routed_skill: "Legacy skill", routed_skills: [] }),
    ]);

    expect(screen.getByText("Routed coworker skill")).toBeVisible();
    expect(screen.getByText("Legacy skill")).toBeVisible();
  });
});

describe("the tooltip", () => {
  const skills = ["Pops", "Expense", "Benefits", "Travel", "Legal"];

  it("names every routed skill, one per line, primary first, on hover", async () => {
    const user = userEvent.setup();
    renderConversation([aiMessage({ routed_skills: skills })]);

    await user.hover(chip(/Pops, Expense/));

    const tooltip = await screen.findByRole("tooltip");
    for (const skill of skills) {
      expect(within(tooltip).getByText(skill)).toBeVisible();
    }
  });

  it("opens on keyboard focus, so it is not hover-only", async () => {
    const user = userEvent.setup();
    renderConversation([aiMessage({ routed_skills: skills })]);

    // Other controls (the thinking toggle) come before the chip; tab until it is reached.
    const target = chip(/Pops, Expense/);
    for (
      let presses = 0;
      presses < 10 && target !== document.activeElement;
      presses++
    ) {
      await user.tab();
    }

    expect(target).toHaveFocus();
    const tooltip = await screen.findByRole("tooltip");
    for (const skill of skills) {
      expect(within(tooltip).getByText(skill)).toBeVisible();
    }
  });

  it("is labelled with the full list for screen readers", () => {
    renderConversation([aiMessage({ routed_skills: skills })]);

    expect(chip("Pops, Expense, Benefits, Travel, Legal")).toBeVisible();
  });

  it("shows a long name in full even when the chip cuts it off", async () => {
    const user = userEvent.setup();
    const long = "A very long skill name that cannot possibly fit in the chip "
      .repeat(3)
      .trim();
    renderConversation([aiMessage({ routed_skills: [long, "Short"] })]);

    await user.hover(chip(/A very long skill name/));

    const tooltip = await screen.findByRole("tooltip");
    expect(within(tooltip).getByText(long)).toBeVisible();
  });
});

describe("when there is nothing to show", () => {
  it.each([
    ["no routed skill", {}],
    ["null skills", { routed_skill: null, routed_skills: null }],
  ])("renders no chip for %s", (_name, overrides) => {
    renderConversation([aiMessage(overrides)]);

    expect(screen.queryByText("Routed coworker skill")).toBeNull();
  });

  it("renders no chip unless the consumer opts in", () => {
    renderConversation([aiMessage({ routed_skills: ["Pops", "Expense"] })], {});

    expect(screen.queryByText("Routed coworker skill")).toBeNull();
  });

  it("puts a chip on each response in a thread, from its own skills", () => {
    renderConversation([
      aiMessage({ id: "a1", content: "First", routed_skills: ["Pops"] }),
      aiMessage({
        id: "a2",
        content: "Second",
        routed_skills: ["Pops", "Expense"],
      }),
    ]);

    expect(
      screen.getAllByText("Routed coworker skill").map((el) => el.textContent),
    ).toEqual(["Routed coworker skill", "Routed coworker skill"]);
  });
});
