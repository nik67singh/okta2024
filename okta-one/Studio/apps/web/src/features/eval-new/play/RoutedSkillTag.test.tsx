import { RoutedSkillTag } from "../../../../../../../npm_libs/conversation/src/components/Conversation/components/RoutedSkillTag/RoutedSkillTag";
import { formatRoutedSkillLabel } from "../../../../../../../npm_libs/conversation/src/components/Conversation/components/RoutedSkillTag/RoutedSkillTag.utils";
import { render, screen } from "@testing-library/react";

describe("formatRoutedSkillLabel", () => {
  it.each([
    [["Benefits advisor"], "Benefits advisor"],
    [["Benefits advisor", "Pops"], "Benefits advisor +1"],
    [["Benefits advisor", "Pops", "Expense"], "Benefits advisor +2"],
    [["Primary", "Second", "Third", "Fourth", "Fifth"], "Primary +4"],
  ])("formats routed skills", (skillNames, expected) => {
    expect(formatRoutedSkillLabel(skillNames)).toBe(expected);
  });
});

it("makes a single truncated routed skill keyboard accessible", () => {
  render(<RoutedSkillTag skillNames={["A very long routed skill name"]} />);

  const trigger = screen.getByLabelText("A very long routed skill name");
  expect(trigger).toHaveAttribute("tabindex", "0");
  expect(trigger).toHaveAttribute("title", "A very long routed skill name");
});

it("uses one coworker label and summarizes additional routed skills", () => {
  const { rerender } = render(
    <RoutedSkillTag skillNames={["Benefits advisor"]} />,
  );
  expect(screen.getByText("Routed coworker skill")).toBeVisible();

  rerender(<RoutedSkillTag skillNames={["Benefits advisor", "IT support"]} />);
  expect(screen.getByText("Routed coworker skill")).toBeVisible();
  expect(screen.getByText("Benefits advisor +1")).toBeVisible();
});
