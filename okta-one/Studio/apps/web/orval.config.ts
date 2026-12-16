import { defineConfig } from "orval";

export default defineConfig({
  studio: {
    input: {
      target: "./openapi/ai-studio.openapi.json",
      filters: {
        mode: "exclude",
        tags: ["health"],
      },
    },
    output: {
      target: "./src/lib/generated/studio/endpoints.ts",
      schemas: "./src/lib/generated/studio/model",
      client: "react-query",
      httpClient: "fetch",
      mode: "tags-split",
      clean: true,
      override: {
        mutator: {
          path: "./src/lib/studioApi/studioFetch.ts",
          name: "studioFetch",
        },
      },
    },
  },
});
