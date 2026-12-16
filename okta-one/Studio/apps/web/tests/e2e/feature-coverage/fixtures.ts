import { test as base, expect } from "@playwright/test";
import { encode } from "next-auth/jwt";
import {
  categories,
  collisions,
  datasets,
  digitalCoworkers,
  expertAgent,
  expertAgents,
  questions,
  tools,
} from "../../fixtures/studio-features";
import { policies, session } from "../../../.storybook/fixtures";

export const test = base.extend<{ apiRequests: string[] }>({
  apiRequests: async ({ context, baseURL }, provide) => {
    const requests: string[] = [];
    const unexpected: string[] = [];
    const name = "authjs.session-token";
    await context.addCookies([
      {
        name,
        value: await encode({
          secret: "local-feature-coverage-not-a-production-secret",
          salt: name,
          token: {
            sub: session.user.id,
            name: session.user.name,
            email: session.user.email,
            accessTokenExpires: Date.now() + 3600_000,
          },
        }),
        url: baseURL!,
        httpOnly: true,
        sameSite: "Lax",
      },
    ]);
    await context.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== baseURL) {
        unexpected.push(request.url());
        await route.abort();
        return;
      }
      if (!url.pathname.startsWith("/api/")) {
        await route.continue();
        return;
      }
      requests.push(`${request.method()} ${url.pathname}`);
      const bodies: Record<string, unknown> = {
        "/api/auth/session": session,
        "/api/rbac/access": {
          isSuperAdmin: true,
          email: session.user.email,
          ownership: {
            skill: expertAgents.map((skill) => skill.skill_id),
          },
          policies,
        },
        "/api/studio/skills": expertAgents,
        "/api/studio/skills/categories": categories,
        "/api/studio/digital-coworkers": {
          items: digitalCoworkers,
          total: digitalCoworkers.length,
        },
        [`/api/studio/skills/${expertAgent.skill_id}`]: expertAgent,
        [`/api/studio/skills/${expertAgent.skill_id}/prompt`]: {
          prompt: "Help employees with support requests.",
        },
        "/api/studio/skills/check-collisions": collisions,
        "/api/studio/tools": tools,
        "/api/studio/tools/healthcheck": { healthy: true, status: "healthy" },
        "/api/studio/eval/datasets": datasets,
        [`/api/studio/eval/datasets/${datasets[0].id}/experiments`]:
          datasets[0].experiments,
        [`/api/studio/eval/datasets/${datasets[0].id}/questions`]: questions,
        "/api/studio/collections": [],
        "/api/studio/rag/collections": [],
        "/api/studio/rag/data-sources": [],
        "/api/fastapi/tools": [],
        "/api/fastapi/expert-agents": expertAgents,
        "/api/fastapi/collections": [],
      };
      if (url.pathname in bodies && request.method() === "GET") {
        await route.fulfill({ json: bodies[url.pathname] });
        return;
      }
      if (
        request.method() === "GET" &&
        /^\/api\/studio\/digital-coworkers\/[^/]+\/logo$/.test(url.pathname)
      ) {
        await route.fulfill({
          body: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" fill="#1662dd"/><circle cx="32" cy="32" r="16" fill="white"/></svg>',
          contentType: "image/svg+xml",
        });
        return;
      }
      if (
        request.method() === "HEAD" &&
        url.pathname === "/api/studio/skills/name-exists"
      ) {
        await route.fulfill({ status: 404 });
        return;
      }
      unexpected.push(`${request.method()} ${url.pathname}`);
      await route.abort();
    });
    await provide(requests);
    expect(unexpected, "Unmocked requests must not reach a service").toEqual(
      [],
    );
  },
});
export { expect };
