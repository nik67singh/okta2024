import { expect, test } from "@playwright/test";
import { config } from "dotenv";
import { encode } from "next-auth/jwt";
import type { ToolListResponse } from "@/lib/apiClient";

config({ path: ".env.local" });

const groups: string[] = [];
const resources = ["Zeta", "Alpha"].map((name) => ({
  id: name.toLowerCase(),
  name: `${name} resource`,
  description: `${name} description`,
  status: name === "Alpha" ? "active" : "draft",
  owners: [`${name.toLowerCase()}@okta.com`],
  updated_at:
    name === "Alpha" ? "2026-01-01T00:00:00Z" : "2026-02-01T00:00:00Z",
  data_source_ids: [],
  collection_ids: [],
}));
const tools: ToolListResponse[] = resources.map((resource) => ({
  id: resource.id,
  name: resource.name,
  mcpServerName: resource.name,
  lastModifiedUser: resource.owners[0],
  lastModifiedDate: resource.updated_at,
  status: resource.id === "alpha" ? "active" : "disabled",
  toolCount: resource.id === "alpha" ? 2 : 10,
}));

const tables = [
  {
    name: "Tools",
    path: "/tools",
    tab: undefined,
    columns: [
      ["Server name", "server name"],
      ["Status", "status"],
      ["Tools", "tools"],
      ["Owner", "owner"],
      ["Last updated", "last updated"],
    ],
  },
  ...["Data Sources", "Collections"].map((tab) => ({
    name: tab,
    path: "/udp-rag",
    tab,
    columns: [
      tab === "Data Sources"
        ? ["Data sources", "data sources"]
        : ["Collections", "collections"],
      ["Description", "description"],
      ["Status", "status"],
      ["Owners", "owners"],
      ["Last updated", "last updated"],
    ],
  })),
];

test.beforeEach(async ({ context, baseURL }) => {
  test.skip(
    !baseURL || !["localhost", "127.0.0.1"].includes(new URL(baseURL).hostname),
    "Requires a local test server",
  );
  const secret = process.env.NEXTAUTH_SECRET;
  test.skip(!secret, "Set NEXTAUTH_SECRET to match the local test server");
  const name = "authjs.session-token";
  await context.addCookies([
    {
      name,
      value: await encode({
        secret: secret!,
        salt: name,
        token: {
          sub: "listing-sort-e2e",
          email: "listing-sort-e2e@okta.com",
          name: "Listing Tester",
          groups,
          accessTokenExpires: Date.now() + 3600_000,
        },
      }),
      url: baseURL!,
      httpOnly: true,
      sameSite: "Lax",
    },
  ]);
});

for (const table of tables) {
  for (const [heading, sortLabel] of table.columns) {
    test(`${table.name}: sentence-case sort tooltips for ${heading}`, async ({
      page,
      context,
    }, testInfo) => {
      const unexpected: string[] = [];
      await context.route("**/api/**", async (route) => {
        const path = new URL(route.request().url()).pathname;
        let body: unknown;
        if (path === "/api/auth/session") {
          body = {
            user: {
              id: "listing-sort-e2e",
              name: "Listing Tester",
              email: "listing-sort-e2e@okta.com",
            },
            groups,
            expires: "2099-01-01T00:00:00Z",
          };
        } else if (path === "/api/rbac/access") {
          body = {
            isSuperAdmin: false,
            email: "listing-sort-e2e@okta.com",
            ownership: {},
          };
        } else if (path === "/api/studio/tools") body = tools;
        else if (
          [
            "/api/studio/rag/data-sources",
            "/api/studio/rag/collections",
          ].includes(path)
        )
          body = resources;
        else if (
          [
            "/api/fastapi/tools",
            "/api/fastapi/collections",
            "/api/studio/rag/consumer-bindings",
          ].includes(path)
        )
          body = [];
        else {
          unexpected.push(`${route.request().method()} ${path}`);
          await route.fulfill({
            status: 501,
            json: { detail: "Unmocked request" },
          });
          return;
        }
        await route.fulfill({ json: body });
      });

      await page.setViewportSize({ width: 1600, height: 1000 });
      await page.goto(table.path);
      if (table.tab)
        await page.getByRole("tab", { name: table.tab, exact: true }).click();
      const column = page
        .getByRole("columnheader")
        .filter({ has: page.getByText(heading, { exact: true }) });
      const control = column.getByRole("button", {
        name: new RegExp(
          `^(Sort by|Sorted by) ${sortLabel} (ascending|descending)$`,
        ),
      });
      const names = page.getByRole("link", { name: /^(Alpha|Zeta) resource$/ });
      await expect(names).toHaveText(["Zeta resource", "Alpha resource"]);
      await expect(column.getByText(heading, { exact: true })).toBeVisible();
      await control.hover();
      await expect(page.getByRole("tooltip")).toHaveText(
        new RegExp(`^Sort by ${sortLabel} (ascending|descending)$`),
      );
      await page.screenshot({ path: testInfo.outputPath("unsorted.png") });
      const initialLabel = await control.getAttribute("aria-label");
      const firstDirection = initialLabel!.endsWith("descending")
        ? "descending"
        : "ascending";
      const secondDirection =
        firstDirection === "ascending" ? "descending" : "ascending";
      await control.focus();
      for (const direction of [firstDirection, secondDirection]) {
        await control.press("Enter");
        await expect(control).toHaveAccessibleName(
          `Sorted by ${sortLabel} ${direction}`,
        );
        await expect(column).toHaveAttribute("aria-sort", direction);
        await control.hover();
        await expect(page.getByRole("tooltip")).toHaveText(
          `Sorted by ${sortLabel} ${direction}`,
        );
        await expect(names).toHaveText(
          direction === "ascending"
            ? ["Alpha resource", "Zeta resource"]
            : ["Zeta resource", "Alpha resource"],
        );
        await expect(column.getByText(heading, { exact: true })).toBeVisible();
        await page.screenshot({
          path: testInfo.outputPath(`${direction}.png`),
        });
      }
      expect(unexpected).toEqual([]);
    });
  }
}
