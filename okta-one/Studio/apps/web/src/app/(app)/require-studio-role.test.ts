import fs from "node:fs";
import path from "node:path";

// BTGAI-3773 option B: every page shows the access-required state for a user
// without its required Studio permission. Segment routes use their layout; the
// root dashboard applies the gate directly in its page.
const appDir = __dirname;
const GATE = "RequireStudioRole";

function read(file: string) {
  return fs.readFileSync(path.join(appDir, file), "utf8");
}

describe("every (app) route renders behind RequireStudioRole", () => {
  it("gates the dashboard with its read policy", () => {
    expect(read("page.tsx")).toContain(`<${GATE} page="dashboard">`);
  });

  const segments = fs
    .readdirSync(appDir, { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name)
    // Route handlers only (no pages) — nothing to render, so nothing to gate.
    .filter((segment) =>
      fs
        .readdirSync(path.join(appDir, segment), { recursive: true })
        .some((file) => String(file).endsWith("page.tsx")),
    );

  it.each(segments)("gates /%s in its layout", (segment) => {
    const layout = path.join(segment, "layout.tsx");
    expect(fs.existsSync(path.join(appDir, layout))).toBe(true);
    expect(read(layout)).toMatch(new RegExp(`<${GATE} page="\\w+">`));
  });
});
