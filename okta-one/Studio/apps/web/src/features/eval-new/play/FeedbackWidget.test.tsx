import {
  FeedbackWidget,
  canReportMisroute,
  isMisrouteFeedbackDisabled,
  isMisrouteReasonDisabled,
} from "../../../../../../../npm_libs/conversation/src/components/FeedbackWidget/FeedbackWidget";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";

const agentOptions = [
  { id: "skill-1", name: "Support agent" },
  { id: "skill-2", name: "Benefits agent" },
];

it("allows misroute feedback without a routed agent", () => {
  expect(canReportMisroute("Wrong agent", undefined, agentOptions)).toBe(true);
  expect(canReportMisroute("Wrong agent", agentOptions[0], agentOptions)).toBe(
    true,
  );
});

it("requires an alternative expected agent", () => {
  expect(
    canReportMisroute("Wrong agent", agentOptions[0], [agentOptions[0]]),
  ).toBe(false);
});

it("keeps the misrouted reason enabled when no routed agent exists", () => {
  expect(
    isMisrouteReasonDisabled("Wrong agent", "Wrong agent", undefined),
  ).toBe(false);
  expect(
    isMisrouteReasonDisabled("Missing content", "Wrong agent", undefined),
  ).toBe(false);
  expect(
    isMisrouteReasonDisabled("Wrong agent", "Wrong agent", agentOptions[0]),
  ).toBe(false);
});

it("keeps misroute detail feedback enabled when no routed agent exists", () => {
  expect(isMisrouteFeedbackDisabled("Wrong agent", undefined)).toBe(false);
  expect(isMisrouteFeedbackDisabled("Wrong agent", agentOptions[0])).toBe(
    false,
  );
  expect(isMisrouteFeedbackDisabled(undefined, undefined)).toBe(false);
});

it("submits a corrected skill when routed-skill metadata is unavailable", async () => {
  const onSubmit = jest.fn().mockResolvedValue(undefined);
  render(
    <FeedbackWidget
      agentOptions={agentOptions}
      misroutedReason="Wrong agent"
      negativeReasons={["Missing content", "Wrong agent"]}
      onSubmit={onSubmit}
    />,
  );

  fireEvent.click(screen.getByRole("button", { name: "Thumbs down" }));

  fireEvent.click(screen.getByRole("radio", { name: "Wrong agent" }));
  fireEvent.click(screen.getByRole("button", { name: /Which agent/ }));
  fireEvent.click(screen.getByRole("option", { name: "Support agent" }));
  fireEvent.click(screen.getByRole("button", { name: "Send feedback" }));

  await waitFor(() =>
    expect(onSubmit).toHaveBeenCalledWith({
      helpful: false,
      reasons: ["Wrong agent"],
      text: undefined,
      correctAgentId: "skill-1",
    }),
  );
});

it("restores focus to the skill picker after selecting a corrected skill", async () => {
  render(
    <FeedbackWidget
      actualAgent={agentOptions[0]}
      agentOptions={agentOptions}
      misroutedReason="Wrong agent"
      negativeReasons={["Wrong agent"]}
      onSubmit={jest.fn().mockResolvedValue(undefined)}
    />,
  );

  fireEvent.click(screen.getByRole("button", { name: "Thumbs down" }));
  fireEvent.click(screen.getByRole("radio", { name: "Wrong agent" }));
  const picker = screen.getByRole("button", { name: /Which agent/ });
  fireEvent.click(picker);
  fireEvent.click(screen.getByRole("option", { name: "Benefits agent" }));

  await waitFor(() => expect(picker).toHaveFocus());
});
