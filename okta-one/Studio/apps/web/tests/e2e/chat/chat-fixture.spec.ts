import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

type ChatFixtureMessage = {
  id: string;
  type: "human" | "ai" | "tool";
  content: string;
};

function loadChatFixture(name: string): ChatFixtureMessage[] {
  const filePath = resolve(
    process.cwd(),
    "tests",
    "fixtures",
    "chat",
    "e2e",
    name,
  );

  return JSON.parse(readFileSync(filePath, "utf8"));
}

test.describe("chat E2E fixtures", () => {
  test("chat-mock.json has the expected deterministic message shape", () => {
    const messages = loadChatFixture("chat-mock.json");

    expect(messages).toHaveLength(50);
    expect(messages.every((message) => message.id)).toBe(true);
    expect(messages.every((message) => message.content.trim().length > 0)).toBe(
      true,
    );
    expect(
      messages.every((message) =>
        ["human", "ai", "tool"].includes(message.type),
      ),
    ).toBe(true);
    expect(messages.some((message) => message.type === "tool")).toBe(true);
    expect(messages.some((message) => message.content.length <= 80)).toBe(true);
    expect(messages.some((message) => message.content.length > 200)).toBe(true);
  });
});
