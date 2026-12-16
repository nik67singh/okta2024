import type { StorybookConfig } from "@storybook/nextjs";
import { dirname, resolve } from "node:path";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const packagePath = (name: string) =>
  dirname(require.resolve(`${name}/package.json`));

const config: StorybookConfig = {
  stories: ["../src/**/*.stories.@(ts|tsx)"],
  staticDirs: ["./public", "../public"],
  addons: [packagePath("@storybook/addon-a11y"), "msw-storybook-addon"],
  framework: {
    name: packagePath("@storybook/nextjs"),
    options: {},
  },
  typescript: {
    reactDocgen: "react-docgen-typescript",
  },
  webpackFinal: (config) => {
    config.resolve = {
      ...config.resolve,
      alias: {
        ...config.resolve?.alias,
        "@": resolve(import.meta.dirname, "../src"),
        "@okta-one/conversation": resolve(
          import.meta.dirname,
          "../../../../npm_libs/conversation/src/index.ts",
        ),
      },
    };
    return config;
  },
};

export default config;
