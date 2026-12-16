import React from "react";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Input } from "@/components/ui/input";

describe("Input", () => {
  it("associates inline errors with the input for assistive technology", () => {
    render(
      <>
        <p id="agent-name-help">Use the public display name.</p>
        <Input
          id="agent-name"
          error="Name is required"
          aria-describedby="agent-name-help"
        />
      </>,
    );

    const input = screen.getByRole("textbox");
    const error = screen.getByText("Name is required");

    expect(error).toHaveAttribute("id", "agent-name-error");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(input).toHaveAttribute(
      "aria-describedby",
      "agent-name-help agent-name-error",
    );
    expect(input).toHaveAccessibleDescription(
      "Use the public display name. Name is required",
    );
  });

  it("preserves caller-provided aria-invalid when there is no error", () => {
    render(
      <Input
        id="agent-name"
        aria-invalid="false"
      />,
    );

    expect(screen.getByRole("textbox")).toHaveAttribute(
      "aria-invalid",
      "false",
    );
  });

  it("uses a caller-provided error id for custom form layouts", () => {
    render(
      <Input
        id="agent-name"
        error="Use a unique agent name"
        errorId="custom-agent-name-error"
      />,
    );

    const input = screen.getByRole("textbox");

    expect(screen.getByText("Use a unique agent name")).toHaveAttribute(
      "id",
      "custom-agent-name-error",
    );
    expect(input).toHaveAttribute(
      "aria-describedby",
      "custom-agent-name-error",
    );
    expect(input).toHaveAccessibleDescription("Use a unique agent name");
  });

  it("generates an error id when the caller does not provide an input id", () => {
    render(<Input error="Email is required" />);

    const input = screen.getByRole("textbox");
    const error = screen.getByText("Email is required");

    expect(error.id).toMatch(/-error$/);
    expect(input).toHaveAttribute("aria-describedby", error.id);
    expect(input).toHaveAccessibleDescription("Email is required");
  });

  it("supports rich error content without breaking the accessible description", () => {
    render(
      <Input
        id="agent-name"
        error={<span>Use at least three characters.</span>}
      />,
    );

    const input = screen.getByRole("textbox");

    expect(
      screen.getByText("Use at least three characters.").closest("p"),
    ).toHaveAttribute("id", "agent-name-error");
    expect(input).toHaveAccessibleDescription("Use at least three characters.");
  });

  it("does not create describedby metadata for an empty error message", () => {
    render(
      <Input
        id="agent-name"
        error=""
        errorId="agent-name-error"
      />,
    );

    const input = screen.getByRole("textbox");

    expect(document.getElementById("agent-name-error")).not.toBeInTheDocument();
    expect(input).not.toHaveAttribute("aria-invalid");
    expect(input).not.toHaveAttribute("aria-describedby");
  });

  it("does not render empty accessibility attributes when no error metadata exists", () => {
    render(<Input id="agent-name" />);

    const input = screen.getByRole("textbox");

    expect(input).not.toHaveAttribute("aria-invalid");
    expect(input).not.toHaveAttribute("aria-describedby");
  });
});
