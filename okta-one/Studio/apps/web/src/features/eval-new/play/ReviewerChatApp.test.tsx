import React from "react";
import { render, screen } from "@testing-library/react";

import { ReviewerChatApp } from "./ReviewerChatApp";

jest.mock("@/components/ui/sonner", () => ({
  Toaster: () => <div data-testid="reviewer-toaster" />,
}));

jest.mock("./PlayWithAgents", () => ({
  ReviewerChatContent: () => <div>Reviewer chat content</div>,
}));

it("mounts toast notifications with the reviewer chat", () => {
  render(<ReviewerChatApp />);

  expect(screen.getByTestId("reviewer-toaster")).toBeInTheDocument();
  expect(screen.getByText("Reviewer chat content")).toBeInTheDocument();
});
