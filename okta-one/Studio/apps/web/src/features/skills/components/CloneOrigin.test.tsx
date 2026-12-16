import { render, screen } from "@testing-library/react";
import { CloneOrigin } from "./CloneOrigin";

describe("CloneOrigin", () => {
  it.each([
    {},
    { source_skill_id: "parent" },
    { source_skill_name: "Parent" },
    { source_skill_id: null, source_skill_name: null },
    { source_skill_id: "parent", source_skill_name: "" },
  ])("omits incomplete attribution: %j", (skill) => {
    const { container } = render(<CloneOrigin skill={skill} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("links the named parent in a safe new tab", () => {
    render(
      <CloneOrigin
        skill={{ source_skill_id: "parent", source_skill_name: "Parent agent" }}
      />,
    );
    expect(screen.getByText(/The coworker skill is cloned from/)).toBeVisible();
    const link = screen.getByRole("link", { name: /Parent agent/ });
    expect(link).toHaveAttribute("href", "/coworker-skills/parent");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });
});
