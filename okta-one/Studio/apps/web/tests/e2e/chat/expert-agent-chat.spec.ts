import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const runLiveStudioTest = process.env.PLAYWRIGHT_LIVE_STUDIO === "1";

function loadPromptFromFixture(): string {
  const filePath = resolve(
    process.cwd(),
    "tests",
    "fixtures",
    "chat",
    "e2e",
    "chat-mock.json",
  );
  const messages = JSON.parse(readFileSync(filePath, "utf8")) as Array<{
    type: string;
    content: string;
  }>;

  return (
    messages.find((message) => message.type === "human")?.content ??
    "What can compliance ethics and equity compensation help me with?"
  );
}

test.describe("Studio expert-agent chat", () => {
  test.skip(
    !runLiveStudioTest,
    "Set PLAYWRIGHT_LIVE_STUDIO=1 and provide an authenticated localhost:3000 session to run this live remote-BFF flow.",
  );

  test("can select legal expert agents and send a message", async ({
    page,
  }) => {
    const prompt = loadPromptFromFixture();

    await page.goto("/play");
    await page
      .getByRole("button", { name: "Select coworker skills", exact: true })
      .click();
    const drawer = page.getByRole("dialog", { name: "Select coworker skills" });
    for (const name of ["compliance-ethics", "equity-compensation"]) {
      await drawer.getByRole("textbox", { name: "Search keywords" }).fill(name);
      await drawer
        .getByRole("row")
        .filter({ hasText: name })
        .getByRole("checkbox")
        .check();
    }
    await drawer.getByRole("button", { name: "Start the Chat" }).click();
    await expect(drawer).not.toBeVisible();

    const composer = page.getByRole("textbox", { name: "Message input" });
    await composer.fill(prompt);
    await expect(composer).toHaveValue(prompt);

    await page
      .getByRole("button", { name: "Send message", exact: true })
      .click();

    await expect(page.getByText(prompt)).toBeVisible();
    await expect(
      page.getByText(/Thinking…|Routed to:|Here's what|I can help/i),
    ).toBeVisible({ timeout: 45_000 });
  });
});
