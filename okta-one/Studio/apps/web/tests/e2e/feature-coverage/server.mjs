import { createServer } from "node:http";

// Synthetic local authentication only. Prevent server-side auth refresh and
// relay configuration from inheriting a developer's live session settings.
process.env.STUDIO_DEV_RELAY_ENABLED = "0";
process.env.NEXTAUTH_SECRET = "local-feature-coverage-not-a-production-secret";
process.env.AUTH_SECRET = "local-feature-coverage-not-a-production-secret";
process.env.NEXTAUTH_URL = "http://127.0.0.1:3012";
process.env.AUTH_TRUST_HOST = "true";
process.env.OKTA_ISSUER = "https://auth.example.invalid";
process.env.OKTA_CLIENT_ID = "feature-test";
process.env.OKTA_CLIENT_SECRET = "feature-test";
const { default: next } = await import("next");
const { default: config } = await import("../../../next.config.mjs");
const app = next({
  dev: true,
  hostname: "127.0.0.1",
  port: 3012,
  conf: { ...config, distDir: "dist/feature-coverage-next" },
});
await app.prepare();
const server = createServer(app.getRequestHandler());
server.listen(3012, "127.0.0.1");
for (const signal of ["SIGTERM", "SIGINT"])
  process.once(signal, () => {
    server.close();
    void app.close().finally(() => process.exit(0));
  });
