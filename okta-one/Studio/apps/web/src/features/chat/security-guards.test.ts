import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

const chatSourceRoot = path.join(process.cwd(), "src/features/chat");

function getProductionSourceFiles(directory: string): string[] {
  return readdirSync(directory).flatMap((entry) => {
    const entryPath = path.join(directory, entry);
    const stats = statSync(entryPath);

    if (stats.isDirectory()) {
      return getProductionSourceFiles(entryPath);
    }

    if (!/\.(ts|tsx)$/.test(entryPath) || /\.test\.(ts|tsx)$/.test(entryPath)) {
      return [];
    }

    return [entryPath];
  });
}

describe("chat security guards", () => {
  it("does not reintroduce browser-stored provider API keys", () => {
    const forbiddenTokens = [
      ["lg:settings:", "openaiApiKey"].join(""),
      ["lg:settings:", "anthropicApiKey"].join(""),
      ["lg:settings:", "googleApiKey"].join(""),
      ["lg:settings:", "tavilyApiKey"].join(""),
      ["lg:chat:", "apiKey"].join(""),
    ];

    const violations = getProductionSourceFiles(chatSourceRoot).flatMap(
      (filePath) => {
        const content = readFileSync(filePath, "utf8");

        return forbiddenTokens
          .filter((token) => content.includes(token))
          .map(
            (token) =>
              `${path.relative(process.cwd(), filePath)} contains ${token}`,
          );
      },
    );

    expect(violations).toEqual([]);
  });

  it("does not reference model-provider apiKeys in chat production code", () => {
    const violations = getProductionSourceFiles(chatSourceRoot).flatMap(
      (filePath) => {
        const content = readFileSync(filePath, "utf8");

        return /\bapiKeys\b/.test(content)
          ? [`${path.relative(process.cwd(), filePath)} contains apiKeys`]
          : [];
      },
    );

    expect(violations).toEqual([]);
  });

  // BTGAI-3847: a run's configurable/metadata keys get copied into LangSmith
  // trace/run metadata unless the configurable key starts with "__" (the
  // agent's auth handler reads the token from the Authorization header
  // instead — see backend/agent/auth.py). These two keys were how the Okta
  // access token leaked into stored conversation data and run metadata.
  it("does not duplicate the Okta access token into run configurable/metadata", () => {
    const forbiddenTokens = ["okta_access_token", "supabaseAccessToken"];

    const violations = getProductionSourceFiles(chatSourceRoot).flatMap(
      (filePath) => {
        const content = readFileSync(filePath, "utf8");

        return forbiddenTokens
          .filter((token) => content.includes(token))
          .map(
            (token) =>
              `${path.relative(process.cwd(), filePath)} contains ${token}`,
          );
      },
    );

    expect(violations).toEqual([]);
  });
});
