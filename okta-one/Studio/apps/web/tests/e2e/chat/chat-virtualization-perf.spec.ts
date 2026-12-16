import { expect, test } from "@playwright/test";

test.describe("chat virtualization performance", () => {
  test("renders chat-mock.json at scale without mounting the whole thread", async ({
    page,
  }) => {
    const start = Date.now();

    await page.goto("/e2e/chat-virtualization");
    const harness = page.getByTestId("chat-virtualization-harness");
    await expect(harness).toBeVisible();

    const timeToHarnessMs = Date.now() - start;
    const messageCount = Number(
      await harness.getAttribute("data-message-count"),
    );
    const virtualRows = page.getByTestId("chat-message-virtual-row");
    await expect(virtualRows.first()).toBeVisible();
    const mountedRows = await virtualRows.count();
    const chatLog = page.getByRole("log", { name: "Chat messages" });
    const totalVirtualHeight = await page
      .getByTestId("chat-message-list")
      .evaluate((element) => element.getBoundingClientRect().height);

    await expect(page.getByText("Chat Virtualization Harness")).toBeVisible();
    await expect(chatLog).toHaveAttribute("aria-live", "polite");
    await expect(chatLog).toHaveAttribute("aria-atomic", "false");
    await expect(chatLog).toHaveAttribute("aria-relevant", "additions text");
    expect(messageCount).toBe(1000);
    expect(mountedRows).toBeGreaterThan(0);
    expect(mountedRows).toBeLessThan(80);
    expect(totalVirtualHeight).toBeGreaterThan(20_000);
    expect(timeToHarnessMs).toBeLessThan(10_000);

    console.log(
      JSON.stringify({
        check: "chat-virtualization-perf",
        messageCount,
        mountedRows,
        totalVirtualHeight,
        timeToHarnessMs,
        status: "good",
      }),
    );
  });
});
