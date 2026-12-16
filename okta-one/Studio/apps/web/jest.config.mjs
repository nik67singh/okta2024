export default {
  preset: "ts-jest/presets/default-esm",
  testEnvironment: "jsdom",
  resolver: "<rootDir>/jest.resolver.cjs",
  roots: ["<rootDir>/src"],
  testMatch: ["**/__tests__/**/*.ts?(x)", "**/?(*.)+(spec|test).ts?(x)"],
  moduleNameMapper: {
    // Shared workspace packages have their own dependency tree. Pin React to
    // the web app's renderer copy so direct component tests cannot load two
    // incompatible React instances.
    "^react$": "<rootDir>/../../node_modules/react",
    "^react/jsx-runtime$": "<rootDir>/../../node_modules/react/jsx-runtime.js",
    "^react/jsx-dev-runtime$":
      "<rootDir>/../../node_modules/react/jsx-dev-runtime.js",
    "^react-dom$": "<rootDir>/../../node_modules/react-dom",
    "^react-dom/(.*)$": "<rootDir>/../../node_modules/react-dom/$1",
    "^@/(.*)$": "<rootDir>/src/$1",
    "^@okta-one/conversation$":
      "<rootDir>/../../../npm_libs/conversation/src/index.ts",
    "^@/tests$": "<rootDir>/src/tests",
    "^@/tests/(.*)$": "<rootDir>/src/tests/$1",
    "^@/components/(.*)$": "<rootDir>/src/components/$1",
    "^@/lib/(.*)$": "<rootDir>/src/lib/$1",
    // Mock image imports
    "\\.(css|less|scss|sass)$": "identity-obj-proxy",
  },
  extensionsToTreatAsEsm: [".ts", ".tsx"],
  transform: {
    "^.+\\.tsx?$": [
      "ts-jest",
      {
        useESM: true,
        tsconfig: {
          jsx: "react-jsx",
          esModuleInterop: true,
          allowSyntheticDefaultImports: true,
          module: "esnext",
          target: "es2020",
        },
      },
    ],
  },
  setupFilesAfterEnv: ["<rootDir>/jest.setup.ts"],
  // Default 5000ms is too tight for React/userEvent-heavy tests under
  // parallel worker load; raise it suite-wide instead of patching timeouts
  // test-by-test as machine load shifts which ones tip over.
  testTimeout: 20000,
  // Unbounded workers (one per core) oversubscribe the CPU alongside
  // whatever else is running on the machine, which is what pushes tests
  // over the timeout in the first place. Capping to half the cores keeps
  // each worker's slice of CPU stable.
  maxWorkers: "50%",
  collectCoverageFrom: [
    "src/**/*.{ts,tsx}",
    "!src/**/*.d.ts",
    "!src/**/*.stories.tsx",
  ],
};
