import { fireEvent, render, screen } from "@testing-library/react";

import { QuickActionsWidget } from "./QuickActions";

const push = jest.fn();

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
}));

describe("QuickActions", () => {
  beforeEach(() => push.mockClear());

  const actions = [
    ["Create coworker skill", "/coworker-skills/create"],
    ["Manage data collections", "/udp-rag?tab=collections"],
    ["Create data source", "/udp-rag/sources/new"],
    ["Test your coworker skill", "/play"],
  ] as const;

  it("renders all dashboard actions with decorative supplied icons", () => {
    const { container } = render(<QuickActionsWidget />);

    expect(
      screen.getByRole("heading", { name: "Quick actions" }),
    ).toBeInTheDocument();
    for (const [name] of actions) {
      expect(
        screen.getByRole("button", { name: new RegExp(name, "i") }),
      ).toBeInTheDocument();
    }
    expect(container.querySelectorAll('img[alt=""]')).toHaveLength(4);
  });

  it.each(actions)("opens %s", (name, route) => {
    render(<QuickActionsWidget />);

    fireEvent.click(
      screen.getByRole("button", { name: new RegExp(name, "i") }),
    );

    expect(push).toHaveBeenCalledWith(route);
  });
});
