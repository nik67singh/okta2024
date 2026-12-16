import fs from "node:fs";
import path from "node:path";

import { flatEnglishMessages } from ".";

const sourceRoot = path.join(process.cwd(), "src");

function listSourceFiles(directory: string): string[] {
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const entryPath = path.join(directory, entry.name);

    if (entry.isDirectory()) {
      if (entry.name === "lib" && entryPath.endsWith(path.join("src", "lib"))) {
        return listSourceFiles(entryPath).filter(
          (filePath) => !filePath.includes(`${path.sep}generated${path.sep}`),
        );
      }

      return listSourceFiles(entryPath);
    }

    return /\.tsx?$/.test(entry.name) ? [entryPath] : [];
  });
}

function readRelative(filePath: string) {
  return path.relative(process.cwd(), filePath);
}

const englishMessageKeys = Object.keys(flatEnglishMessages);

// Backticks are matched separately from plain quotes so a template literal's
// interior quotes (e.g. a ternary like `${cond ? "a" : "b"}`) don't get
// mistaken for the literal's closing delimiter.
function extractTranslateKeys(source: string): string[] {
  const templateKeys = [...source.matchAll(/translate\(\s*`([^`]*)`/g)].map(
    (match) => match[1],
  );
  const quotedKeys = [
    ...source.matchAll(/translate\(\s*["']([^"']+)["']/g),
  ].map((match) => match[1]);
  return [...templateKeys, ...quotedKeys];
}

// A key with a `${...}` interpolation (e.g. `studio.foo.${key}`) is resolved
// at runtime, so it can only be checked by confirming some English message
// exists under that dynamic key's static prefix.
function isKnownKey(key: string): boolean {
  const dynamicIndex = key.indexOf("${");
  if (dynamicIndex === -1) return key in flatEnglishMessages;

  const prefix = key.slice(0, dynamicIndex);
  return englishMessageKeys.some((messageKey) => messageKey.startsWith(prefix));
}

describe("Studio localization", () => {
  it("has an English message for every translate() key", () => {
    const missingKeys = listSourceFiles(sourceRoot).flatMap((filePath) => {
      const source = fs.readFileSync(filePath, "utf8");
      const keys = extractTranslateKeys(source);

      return keys
        .filter((key) => !isKnownKey(key))
        .map((key) => `${readRelative(filePath)} -> ${key}`);
    });

    expect(missingKeys).toEqual([]);
  });

  it("keeps shared runtime copy and listing Storybook demo chrome localized", () => {
    const filesToCheck = [
      "src/app/(app)/coworker-skills/(browse)/layout.tsx",
      "src/app/(app)/coworker-skills-new/page.tsx",
      "src/app/(app)/coworker-skills-old/page.tsx",
      "src/app/(app)/tools/page.tsx",
      "src/app/(app)/udp-rag/page.tsx",
      "src/components/common/details-drawer/ResourceDetailsDrawer.tsx",
      "src/components/common/details-drawer/atoms/DetailsDrawerEmptyState.tsx",
      "src/components/common/details-drawer/atoms/DetailsDrawerErrorState.tsx",
      "src/components/common/details-drawer/atoms/DetailsDrawerLoadingState.tsx",
      "src/components/common/listing/ListingPageTemplate.stories.tsx",
      "src/features/collections/useAllCollections.ts",
      "src/providers/OdysseyAppProvider.tsx",
    ];
    const hardcodedCopyPattern =
      /(?:aria-label|ariaLabel|description|heading|label|placeholder|text|title)\s*=\s*["']([^"']*[A-Za-z][^"']*)["']|>\s*([A-Z][A-Za-z0-9 ,()/#:._-]{2,})\s*</g;
    const violations = filesToCheck.flatMap((relativePath) => {
      const filePath = path.join(process.cwd(), relativePath);
      const source = fs.readFileSync(filePath, "utf8");

      return [...source.matchAll(hardcodedCopyPattern)].map((match) => {
        const value = match[1] ?? match[2];
        return `${relativePath} -> ${value}`;
      });
    });

    expect(violations).toEqual([]);
  });
});
