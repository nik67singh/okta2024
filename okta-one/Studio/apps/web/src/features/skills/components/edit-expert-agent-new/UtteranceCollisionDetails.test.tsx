import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { UtteranceCollisionDetails } from "./UtteranceCollisionDetails";

describe("UtteranceCollisionDetails", () => {
  it("links to the matched agent's view drawer in a new tab", () => {
    const skillId = "b2b10c26-2c74-428c-8058-3c518756c562";
    render(
      <OdysseyProvider>
        <UtteranceCollisionDetails
          collisions={[
            {
              utterance_text: "Reset password",
              matched_skill_id: skillId,
              matched_skill_name: "Other agent",
              matched_utterance_text: "Reset my password",
              similarity: 0.9,
            },
          ]}
        />
      </OdysseyProvider>,
    );
    const link = screen.getByRole("link", { name: /Other agent/ });
    expect(link).toHaveAttribute("href", `/coworker-skills/${skillId}`);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it.each([
    ["hover", 2],
    ["hover", 3],
    ["hover", 4],
    ["focus", 2],
    ["focus", 3],
    ["focus", 4],
  ] as const)(
    "shows the owner summary on %s with %i owners",
    async (interaction, ownerCount) => {
      const user = userEvent.setup();
      const emails = [
        "primary.owner@okta.com",
        "second.owner@okta.com",
        "third.owner@okta.com",
        "fourth.owner@okta.com",
      ].slice(0, ownerCount);
      render(
        <OdysseyProvider>
          <UtteranceCollisionDetails
            collisions={[
              {
                utterance_text: "Reset password",
                matched_skill_id: "other-agent",
                matched_skill_name: "Other agent",
                matched_utterance_text: "Reset my password",
                similarity: 0.9,
                owners: emails.map((email, index) => ({
                  email,
                  name: index === 0 ? "Primary Owner" : null,
                })),
              },
            ]}
          />
        </OdysseyProvider>,
      );
      // The name and the "+N" badge are separate nodes inside the focusable
      // trigger, so match on the trigger's combined text.
      const summaryText = `Primary Owner +${ownerCount - 1}`;
      const ownerSummary = screen.getByText(
        (_, element) =>
          element?.getAttribute("tabindex") === "0" &&
          element.textContent?.replace(/\s+/g, " ").trim() === summaryText,
      );
      expect(ownerSummary).toHaveAttribute("tabindex", "0");
      expect(screen.queryByText(emails[1])).not.toBeInTheDocument();
      expect(screen.queryByText("-")).not.toBeInTheDocument();
      if (interaction === "hover") {
        await user.hover(ownerSummary);
      } else {
        await user.tab();
        await user.tab();
        await user.tab();
        expect(ownerSummary).toHaveFocus();
      }
      expect(await screen.findByRole("tooltip")).toHaveTextContent(
        ["Primary Owner", "Second Owner", "Third Owner", "Fourth Owner"]
          .slice(0, ownerCount)
          .join(", "),
      );
      expect(screen.getByRole("tooltip")).not.toHaveTextContent("@okta.com");
    },
  );

  it.each(["Primary Owner", null, ""])(
    "shows a single owner without a tooltip (display name: %s)",
    async (displayName) => {
      const user = userEvent.setup();
      render(
        <OdysseyProvider>
          <UtteranceCollisionDetails
            collisions={[
              {
                utterance_text: "Reset password",
                matched_skill_id: "other-agent",
                matched_skill_name: "Other agent",
                matched_utterance_text: "Reset my password",
                similarity: 0.9,
                owners: [
                  {
                    email: "primary.owner@okta.com",
                    name: displayName,
                  },
                ],
              },
            ]}
          />
        </OdysseyProvider>,
      );
      const owner = screen.getByText("Primary Owner");
      expect(owner).not.toHaveAttribute("tabindex");
      await user.hover(owner);
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();
    },
  );

  it.each([undefined, []])("shows a dash when owners are %s", (owners) => {
    render(
      <OdysseyProvider>
        <UtteranceCollisionDetails
          collisions={[
            {
              utterance_text: "Reset password",
              matched_skill_id: "other-agent",
              matched_skill_name: "Other agent",
              matched_utterance_text: "Reset my password",
              similarity: 0.9,
              owners,
            },
          ]}
        />
      </OdysseyProvider>,
    );
    expect(screen.getByText("-")).toBeInTheDocument();
  });

  it.each([
    {
      similarities: [0.75],
      agentIds: ["agent-1"],
      title: "Collisions with 1 coworker skill with high similarity",
      guidance: "singleHigh",
    },
    {
      similarities: [0.55],
      agentIds: ["agent-1"],
      title: "Collisions with 1 coworker skill with medium similarity",
      guidance: "medium",
    },
    {
      similarities: [0.55, 0.6],
      agentIds: ["agent-1", "agent-2"],
      title: "Collisions with 2 coworker skills with medium similarity",
      guidance: "medium",
    },
    {
      similarities: [0.85, 0.95],
      agentIds: ["agent-1", "agent-2"],
      title: "Collisions with 2 coworker skills with high similarity",
      guidance: "multipleHigh",
    },
    {
      similarities: [0.55, 0.95, 0.87],
      agentIds: ["agent-1", "agent-2", "agent-3"],
      title:
        "Collisions with 3 coworker skills with high and medium similarity",
      guidance: "multipleHigh",
    },
    {
      similarities: [0.55, 0.95],
      agentIds: ["agent-1", "agent-1"],
      title: "Collisions with 1 coworker skill with high and medium similarity",
      guidance: "singleHigh",
    },
    {
      similarities: [0.9],
      agentIds: ["agent-1"],
      title: "Collisions with 1 coworker skill with high similarity",
      guidance: "singleHigh",
    },
    {
      similarities: [0.85, 0.95],
      agentIds: ["agent-1", "agent-1"],
      title: "Collisions with 1 coworker skill with high similarity",
      guidance: "singleHigh",
    },
    {
      similarities: [0.55, 0.95],
      agentIds: ["agent-1", "agent-2"],
      title:
        "Collisions with 2 coworker skills with high and medium similarity",
      guidance: "singleHigh",
    },
    {
      similarities: [0.46, 0.44],
      agentIds: ["test", "asdad"],
      title: "Collisions with 2 coworker skills with medium similarity",
      guidance: "medium",
    },
    {
      similarities: [0.55, 0.58, 0.6],
      agentIds: ["asdasd", "asdasd", "asdsad"],
      title: "Collisions with 2 coworker skills with medium similarity",
      guidance: "medium",
    },
    {
      similarities: [1, 0.82, 0.55],
      agentIds: ["asd", "asd", "asd"],
      title: "Collisions with 1 coworker skill with high and medium similarity",
      guidance: "singleHigh",
    },
    {
      similarities: [0.64, 0.62, 0.57],
      agentIds: ["asd", "asd", "asd"],
      title: "Collisions with 1 coworker skill with medium similarity",
      guidance: "medium",
    },
    {
      similarities: [0.1],
      agentIds: ["agent-1"],
      title: "Collisions with 1 coworker skill with low similarity",
      guidance: "low",
    },
    {
      similarities: [0.1, 0.35],
      agentIds: ["agent-1", "agent-2"],
      title: "Collisions with 2 coworker skills with low similarity",
      guidance: "low",
    },
  ])(
    "shows $title with matching guidance",
    ({ similarities, agentIds, title, guidance }) => {
      render(
        <OdysseyProvider>
          <UtteranceCollisionDetails
            collisions={similarities.map((similarity, index) => ({
              utterance_text: "Reset password",
              matched_skill_id: agentIds[index],
              matched_skill_name: `Other agent ${agentIds[index]}`,
              matched_utterance_text: `Password question ${index}`,
              similarity,
            }))}
          />
        </OdysseyProvider>,
      );
      expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
      expect(screen.getAllByRole("link", { name: /Other agent/ })).toHaveLength(
        similarities.length,
      );
      const messages = {
        singleHigh:
          "This utterance has high similarity to another coworker skill's utterance, which affects routing accuracy - it must be resolved before you can submit for review. Reach out to the owners below, then rewrite your utterance to be more specific to your coworker skill.",
        multipleHigh:
          "This utterance has high similarity to other coworker skills' utterances, which affects routing accuracy - it must be resolved before you can submit for review. Reach out to the owners below, then rewrite your utterance to be more specific to your coworker skill.",
        medium:
          "This utterance has some similarity to another coworker skill's utterance, but it won't block submission. You may want to make it more distinct for better routing accuracy.",
        low: "This utterance has low similarity to another coworker skill's utterance. It's unlikely to affect routing accuracy, but you can review it below.",
      };
      for (const [variant, message] of Object.entries(messages)) {
        if (variant === guidance) {
          expect(screen.getByText(message)).toBeInTheDocument();
        } else {
          expect(screen.queryByText(message)).not.toBeInTheDocument();
        }
      }
      expect(screen.getAllByText(/^This utterance has /)).toHaveLength(1);
    },
  );

  it("does not show collision details for empty results", () => {
    const { container } = render(<UtteranceCollisionDetails collisions={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it.each(["hover", "focus"])(
    "reveals the full collision utterance on %s using the listing tooltip",
    async (interaction) => {
      const user = userEvent.setup();
      const utterance =
        "Help me reset my employee account password and recover access to all of my company applications after replacing my phone.";
      render(
        <OdysseyProvider>
          <UtteranceCollisionDetails
            collisions={[
              {
                utterance_text: "Reset password",
                matched_skill_id: "other-agent",
                matched_skill_name: "Other agent",
                matched_utterance_text: utterance,
                similarity: 0.79,
              },
            ]}
          />
        </OdysseyProvider>,
      );

      const trigger = screen.getByText(utterance);
      expect(trigger).toHaveClass("trigger");
      expect(trigger).toHaveAttribute("tabindex", "0");
      expect(trigger.parentElement).toHaveStyle({ "min-inline-size": "0" });
      expect(screen.queryByRole("tooltip")).not.toBeInTheDocument();

      if (interaction === "hover") {
        await user.hover(trigger);
      } else {
        await user.tab();
        await user.tab();
        expect(trigger).toHaveFocus();
      }

      expect(await screen.findByRole("tooltip")).toHaveTextContent(utterance);
    },
  );
});
