import type { TestRunnerConfig } from "@storybook/test-runner";
import { getStoryContext } from "@storybook/test-runner";
import axe from "axe-core";
type Page = Parameters<NonNullable<TestRunnerConfig["preVisit"]>>[0];
const blockedRequests = new WeakMap<Page, string[]>();

const config: TestRunnerConfig = {
  async preVisit(page) {
    if (!blockedRequests.has(page)) {
      page.on("console", (message) => {
        if (message.text().includes("[Storybook] Blocked unmocked request:")) {
          blockedRequests.get(page)?.push(message.text());
        }
      });
    }
    blockedRequests.set(page, []);
    await page.emulateMedia({ reducedMotion: "reduce" });
  },
  async postVisit(page, context) {
    const unexpected = blockedRequests.get(page) ?? [];
    if (unexpected.length) throw new Error(unexpected.join("\n"));
    const story = await getStoryContext(page, context);
    if (story.parameters.a11y?.test !== "error") return;
    await page.addScriptTag({ content: axe.source });
    const violations = await page.evaluate(async () => {
      const results = await (
        window as typeof window & { axe: typeof axe }
      ).axe.run(document.body, {
        runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21aa"] },
      });
      return results.violations.map(({ id, nodes }) => ({
        id,
        targets: nodes.map((node) => node.target),
      }));
    });
    if (violations.length) throw new Error(JSON.stringify(violations, null, 2));
  },
};
export default config;
