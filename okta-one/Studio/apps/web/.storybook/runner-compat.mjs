import { jest } from "@jest/globals";
import * as common from "storybook/internal/common";
import { resolve } from "node:path";

// Jest cannot install Storybook's process-wide TypeScript loader. Load only
// this runner's local configuration through Jest's existing transform instead.
jest.unstable_mockModule("storybook/internal/common", () => ({
  ...common,
  serverRequire: async (file) =>
    file === resolve(import.meta.dirname, "test-runner")
      ? (await import("./test-runner.ts")).default
      : common.serverRequire(file),
}));
