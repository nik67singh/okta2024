/**
 * Tests for EmailPillsInput component
 * Multi-owner email input with validation, deduplication, and pill management
 */

import React from "react";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { EmailPillsInput } from "./email-pills-input";

describe("EmailPillsInput", () => {
  describe("Rendering", () => {
    it("renders input field with placeholder", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );
      const input = screen.getByPlaceholderText("team@okta.com");
      expect(input).toBeInTheDocument();
    });

    it("renders custom placeholder", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
          placeholder="owner@company.com"
        />,
      );
      expect(
        screen.getByPlaceholderText("owner@company.com"),
      ).toBeInTheDocument();
    });

    it("renders help text", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
          helpText="Custom help"
        />,
      );
      expect(screen.getByText("Custom help")).toBeInTheDocument();
    });

    it("renders Add button", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );
      const button = screen.getByRole("button", { name: /add/i });
      expect(button).toBeInTheDocument();
    });

    it("renders pills for existing emails", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={["alice@example.com", "bob@example.com"]}
          onChange={onChange}
        />,
      );
      expect(screen.getByText("alice@example.com")).toBeInTheDocument();
      expect(screen.getByText("bob@example.com")).toBeInTheDocument();
    });

    it("renders remove buttons for each pill", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={["alice@example.com", "bob@example.com"]}
          onChange={onChange}
        />,
      );
      const removeButtons = screen.getAllByRole("button", { name: /remove/i });
      expect(removeButtons).toHaveLength(2);
    });

    it("does not render remove button when disabled", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={["alice@example.com"]}
          onChange={onChange}
          disabled
        />,
      );
      const removeButton = screen.queryByRole("button", {
        name: /remove alice/i,
      });
      expect(removeButton).not.toBeInTheDocument();
    });
  });

  describe("Email Validation", () => {
    it("accepts valid email", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );
      const input = screen.getByPlaceholderText(
        "team@okta.com",
      ) as HTMLInputElement;

      await user.type(input, "valid@example.com");
      expect(input).toHaveAttribute("aria-invalid", "false");
    });

    it("rejects invalid email without @", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );
      const input = screen.getByPlaceholderText(
        "team@okta.com",
      ) as HTMLInputElement;

      await user.type(input, "notanemail");
      expect(input).toHaveAttribute("aria-invalid", "true");
    });

    it("rejects invalid email without domain", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );
      const input = screen.getByPlaceholderText(
        "team@okta.com",
      ) as HTMLInputElement;

      await user.type(input, "user@");
      expect(input).toHaveAttribute("aria-invalid", "true");
    });

    it("normalizes email to lowercase", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );
      const input = screen.getByPlaceholderText(
        "team@okta.com",
      ) as HTMLInputElement;
      const button = screen.getByRole("button", { name: /add/i });

      await user.type(input, "Alice@Example.Com");
      await user.click(button);

      expect(onChange).toHaveBeenCalledWith(["alice@example.com"]);
    });
  });

  describe("Adding Emails", () => {
    it("adds email via Add button click", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );

      const input = screen.getByPlaceholderText("team@okta.com");
      const button = screen.getByRole("button", { name: /add/i });

      await user.type(input, "newowner@example.com");
      await user.click(button);

      expect(onChange).toHaveBeenCalledWith(["newowner@example.com"]);
    });

    it("adds email via Enter key", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );

      const input = screen.getByPlaceholderText("team@okta.com");
      await user.type(input, "newowner@example.com{Enter}");

      expect(onChange).toHaveBeenCalledWith(["newowner@example.com"]);
    });

    it("clears input after adding email", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );

      const input = screen.getByPlaceholderText(
        "team@okta.com",
      ) as HTMLInputElement;
      const button = screen.getByRole("button", { name: /add/i });

      await user.type(input, "newowner@example.com");
      await user.click(button);

      expect(input.value).toBe("");
    });

    it("does not add empty email", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );

      const button = screen.getByRole("button", { name: /add/i });
      await user.click(button);

      expect(onChange).not.toHaveBeenCalled();
    });

    it("disables Add button for invalid email", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
        />,
      );

      const input = screen.getByPlaceholderText("team@okta.com");
      const button = screen.getByRole("button", { name: /add/i });

      await user.type(input, "invalid-email");

      expect(button).toBeDisabled();
    });

    it("disables Add button when disabled prop is true", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
          disabled
        />,
      );

      const button = screen.getByRole("button", { name: /add/i });
      expect(button).toBeDisabled();
    });
  });

  describe("Deduplication", () => {
    it("prevents adding duplicate email (case-insensitive)", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={["owner@example.com"]}
          onChange={onChange}
        />,
      );

      const input = screen.getByPlaceholderText(
        "team@okta.com",
      ) as HTMLInputElement;
      const button = screen.getByRole("button", { name: /add/i });

      await user.type(input, "Owner@Example.Com");

      expect(button).toBeDisabled();
      expect(input).toHaveAttribute("aria-invalid", "true");
      expect(onChange).not.toHaveBeenCalled();
    });

    it("allows adding email if case differs but not duplicate", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={["owner1@example.com"]}
          onChange={onChange}
        />,
      );

      const input = screen.getByPlaceholderText("team@okta.com");
      const button = screen.getByRole("button", { name: /add/i });

      await user.type(input, "Owner2@Example.Com");
      await user.click(button);

      expect(onChange).toHaveBeenCalledWith([
        "owner1@example.com",
        "owner2@example.com",
      ]);
    });
  });

  describe("Removing Emails", () => {
    it("removes email when clicking remove button", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();
      render(
        <EmailPillsInput
          value={["alice@example.com", "bob@example.com"]}
          onChange={onChange}
        />,
      );

      const removeButtons = screen.getAllByRole("button");
      const aliceRemoveButton = removeButtons.find(
        (btn) => btn.getAttribute("aria-label") === "Remove alice@example.com",
      );

      await user.click(aliceRemoveButton!);

      expect(onChange).toHaveBeenCalledWith(["bob@example.com"]);
    });

    it("removes multiple emails sequentially", async () => {
      const onChange = jest.fn();
      const user = userEvent.setup();

      render(
        <EmailPillsInput
          value={[
            "alice@example.com",
            "bob@example.com",
            "charlie@example.com",
          ]}
          onChange={onChange}
        />,
      );

      const removeButtons = screen.getAllByRole("button");
      const firstRemove = removeButtons.find(
        (btn) => btn.getAttribute("aria-label") === "Remove alice@example.com",
      );

      await user.click(firstRemove!);
      expect(onChange).toHaveBeenCalledWith([
        "bob@example.com",
        "charlie@example.com",
      ]);
    });
  });

  describe("Accessibility", () => {
    it("input has proper id attribute", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[]}
          onChange={onChange}
          id="owner-emails"
        />,
      );

      const input = screen.getByPlaceholderText("team@okta.com");
      expect(input).toHaveAttribute("id", "owner-emails");
    });

    it("pills have remove button with descriptive aria-label", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={["alice@example.com"]}
          onChange={onChange}
        />,
      );

      const removeButton = screen.getByRole("button", {
        name: /remove alice@example.com/i,
      });
      expect(removeButton).toBeInTheDocument();
    });

    it("remove button has aria-hidden icon", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={["alice@example.com"]}
          onChange={onChange}
        />,
      );

      const removeButton = screen.getByRole("button", {
        name: /remove alice@example.com/i,
      });
      const icon = removeButton.querySelector("svg");
      expect(icon).toHaveAttribute("aria-hidden", "true");
    });
  });

  describe("Multiple Owners (BTGAI-1697)", () => {
    it("renders multiple owners as pills", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[
            "alice@example.com",
            "bob@example.com",
            "charlie@example.com",
          ]}
          onChange={onChange}
        />,
      );

      expect(screen.getByText("alice@example.com")).toBeInTheDocument();
      expect(screen.getByText("bob@example.com")).toBeInTheDocument();
      expect(screen.getByText("charlie@example.com")).toBeInTheDocument();
    });

    it("preserves order of owners", () => {
      const onChange = jest.fn();
      render(
        <EmailPillsInput
          value={[
            "alice@example.com",
            "bob@example.com",
            "charlie@example.com",
          ]}
          onChange={onChange}
        />,
      );

      const pills = screen.getAllByText(/@example.com/);
      expect(pills[0]).toHaveTextContent("alice@example.com");
      expect(pills[1]).toHaveTextContent("bob@example.com");
      expect(pills[2]).toHaveTextContent("charlie@example.com");
    });
  });
});
