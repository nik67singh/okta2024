const { getJestConfig } = require("@storybook/test-runner");
module.exports = {
  ...getJestConfig(),
  rootDir: __dirname,
  setupFiles: ["<rootDir>/.storybook/runner-compat.mjs"],
  modulePathIgnorePatterns: ["<rootDir>/.next/", "<rootDir>/storybook-static/"],
};
