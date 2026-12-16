import { expect, test, type Page, type Route } from "@playwright/test";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import {
  DEFAULT_E2E_USER,
  mockAuthenticatedUser,
} from "../shared/mock-session";

type ConnectorFixture = {
  id: string;
  source_type: string;
  name: string;
  ui_config: { fields: unknown[] };
};

type MutationCapture = {
  url: string;
  body: unknown;
};

type MockResponse = {
  status?: number;
  body: unknown;
};

type RouteState = {
  connectorRequests: URL[];
  createRequests: MutationCapture[];
  transitionRequests: MutationCapture[];
  mutationOrder: ("create" | "transition")[];
};

const CREATED_DATA_SOURCE_ID = "00000000-0000-4000-8000-000000000002";
const CONNECTORS_PATH = "/api/studio/rag/connectors";
const DATA_SOURCES_PATH = "/api/fastapi/rag/data-sources";
const TRANSITION_PATH = `${DATA_SOURCES_PATH}/${CREATED_DATA_SOURCE_ID}/transition`;
const CREATE_PAGE_PATH = "/e2e/add-data-source";

// Copy comes from apps/web/src/locales/en.json. If the UI copy changes, this
// spec fails until the matching expectation is updated.
const COPY = {
  createTitle: "Create data source",
  stepDefine: "Define data source",
  stepReview: "Review and create",
  next: "Next",
  saveDraft: "Save as draft",
  submitForReview: "Submit for review",
  nameLabel: "Data source name",
  descriptionLabel: "Description",
  validationSummary: "Fix the highlighted fields to continue.",
} as const;

// Option labels as the UI renders them. CONFIDENTIAL is shown as "Limited", and
// the redact PII policy as "Mask PII".
const CLASSIFICATION_LABEL = "Limited";
const PII_POLICY_LABEL = "Mask PII";

const WIZARD_VALUES = {
  name: "E2E Product Documentation",
  description: "Product documentation used by the E2E test suite.",
  baseUrl: "https://docs.example.com",
  seedUrls: [
    "https://docs.example.com/getting-started",
    "https://docs.example.com/admin-guide",
  ],
  exclusionPattern: "/drafts/*",
  classification: "CONFIDENTIAL",
  piiHandling: "redact",
} as const;

const CREATE_PAGE_URL = /\/e2e\/add-data-source$/;

function assertRouteContract(
  condition: unknown,
  message: string,
): asserts condition {
  if (!condition) throw new Error(`Unexpected E2E request: ${message}`);
}

export function loadConnectorFixture(): ConnectorFixture[] {
  // Resolved from this spec's folder, so it works whatever the working directory.
  const fixturePath = fileURLToPath(
    new URL("../../fixtures/udp-rag/e2e/connectors.json", import.meta.url),
  );
  const fixture = JSON.parse(readFileSync(fixturePath, "utf8")) as unknown;

  assertRouteContract(Array.isArray(fixture), "connector fixture not an array");
  assertRouteContract(fixture.length > 0, "connector fixture is empty");
  return fixture as ConnectorFixture[];
}

// The listing pager also has a "Next" button, so scope to the stepper's own
// control to avoid a strict-mode clash.
function wizardNext(page: Page) {
  return page
    .getByTestId("workflow-stepper-next")
    .getByRole("button", { name: COPY.next });
}

function expectedCreatePayload(connector: ConnectorFixture) {
  return {
    connector_id: connector.id,
    connector_type: connector.source_type,
    name: WIZARD_VALUES.name,
    connector_values: {
      base_url: WIZARD_VALUES.baseUrl,
      render_javascript: "true",
      seed_urls: [...WIZARD_VALUES.seedUrls],
    },
    pii_handling: WIZARD_VALUES.piiHandling,
    classification: WIZARD_VALUES.classification,
    chunking_strategy: "smart",
    // The wizard has no custom-tag input, so no tags are sent.
    tags: [],
    owners: [DEFAULT_E2E_USER.email],
    exclusion_filters: [WIZARD_VALUES.exclusionPattern],
    use_case: WIZARD_VALUES.description,
  };
}

function newRouteState(): RouteState {
  return {
    connectorRequests: [],
    createRequests: [],
    transitionRequests: [],
    mutationOrder: [],
  };
}

async function mockConnectors(
  page: Page,
  connectors: ConnectorFixture[],
  state: RouteState,
) {
  await page.route(/\/api\/studio\/rag\/connectors(?:\?.*)?$/, (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const sourceTypes = url.searchParams.getAll("source_type");

    assertRouteContract(request.method() === "GET", "connectors not GET");
    assertRouteContract(url.pathname === CONNECTORS_PATH, url.pathname);

    state.connectorRequests.push(url);
    const matching =
      sourceTypes.length === 0
        ? connectors
        : connectors.filter((c) => c.source_type === sourceTypes[0]);

    return route.fulfill({
      contentType: "application/json",
      body: JSON.stringify(matching),
    });
  });
}

async function mockDataSourceMutations(
  page: Page,
  state: RouteState,
  options: { create?: MockResponse; transition?: MockResponse } = {},
) {
  await page.route(
    /\/api\/(?:fastapi|studio)\/rag\/data-sources(?:\/[^/?]+\/transition)?(?:\?.*)?$/,
    (route: Route) => {
      const request = route.request();
      const url = new URL(request.url());

      assertRouteContract(request.method() === "POST", "mutation not POST");

      const capture: MutationCapture = {
        url: url.pathname,
        body: request.postDataJSON(),
      };

      // The generated client rewrites /api/* to /api/studio/*, so the create route
      // can arrive under either prefix.
      if (
        url.pathname === DATA_SOURCES_PATH ||
        url.pathname ===
          DATA_SOURCES_PATH.replace("/api/fastapi/", "/api/studio/")
      ) {
        state.mutationOrder.push("create");
        state.createRequests.push(capture);
        const response = options.create ?? {
          body: { id: CREATED_DATA_SOURCE_ID },
        };
        return route.fulfill({
          status: response.status ?? 200,
          contentType: "application/json",
          body: JSON.stringify(response.body),
        });
      }

      // The generated client rewrites /api/* to /api/studio/*, so accept either prefix.
      assertRouteContract(
        url.pathname === TRANSITION_PATH ||
          url.pathname ===
            TRANSITION_PATH.replace("/api/fastapi/", "/api/studio/"),
        `unexpected mutation path ${url.pathname}`,
      );
      state.mutationOrder.push("transition");
      state.transitionRequests.push(capture);
      const response = options.transition ?? {
        body: { id: CREATED_DATA_SOURCE_ID, status: "pending_review" },
      };
      return route.fulfill({
        status: response.status ?? 200,
        contentType: "application/json",
        body: JSON.stringify(response.body),
      });
    },
  );
}

export async function installMockedBackend(
  page: Page,
  options: { create?: MockResponse; transition?: MockResponse } = {},
): Promise<RouteState> {
  const state = newRouteState();
  await mockAuthenticatedUser(page);
  await mockConnectors(page, loadConnectorFixture(), state);
  await mockDataSourceMutations(page, state, options);
  return state;
}

// Walks the wizard through the review step. The connector is picked from the
// fixture so the test does not depend on a hard-coded connector name.
// Two bulk lists share the same "Add" button label, so the button is taken from
// the same container as its own field.
async function addEntryToBulkList(page: Page, fieldLabel: string) {
  await page
    .getByLabel(fieldLabel)
    .locator("xpath=ancestor::*[.//button[normalize-space()='Add']][1]")
    .getByRole("button", { name: "Add", exact: true })
    .click();
}

export async function fillWizardToReview(
  page: Page,
  connector: ConnectorFixture,
) {
  await page.goto(CREATE_PAGE_PATH);
  await expect(
    page.getByRole("heading", { name: COPY.createTitle }),
  ).toBeVisible();

  await page.getByLabel(COPY.nameLabel).fill(WIZARD_VALUES.name);
  await page.getByLabel(COPY.descriptionLabel).fill(WIZARD_VALUES.description);
  await wizardNext(page).click();

  await page.getByRole("combobox", { name: "Source system" }).click();
  await page.getByRole("option", { name: connector.name }).click();
  await page.getByLabel("Base URL").fill(WIZARD_VALUES.baseUrl);

  // Each bulk-list entry is typed into its field and then added with that
  // field's own Add button. Adding one entry at a time keeps each URL separate.
  for (const seedUrl of WIZARD_VALUES.seedUrls) {
    await page.getByLabel("Seed URLs").fill(seedUrl);
    await addEntryToBulkList(page, "Seed URLs");
  }

  await page
    .getByLabel("Exclusion filters")
    .fill(WIZARD_VALUES.exclusionPattern);
  await addEntryToBulkList(page, "Exclusion filters");
  await wizardNext(page).click();

  await page.getByRole("radio", { name: CLASSIFICATION_LABEL }).check();
  await page.getByRole("radio", { name: PII_POLICY_LABEL }).check();
  await wizardNext(page).click();

  // The ownership step is pre-filled with the signed-in user as primary owner.
  await expect(
    page.getByRole("heading", { name: "Define ownership" }),
  ).toBeVisible();
  await wizardNext(page).click();

  await expect(
    page.getByRole("heading", { name: COPY.stepReview }),
  ).toBeVisible();
}

test.describe("Add data source wizard", () => {
  // The generated client sends /api/studio/* paths, so the mutation routes cover
  // both /api/fastapi/* and /api/studio/* to keep every wizard call mocked.
  test("requires a name before advancing past the first step", async ({
    page,
  }) => {
    await installMockedBackend(page);
    await page.goto(CREATE_PAGE_PATH);

    await wizardNext(page).click();

    await expect(
      page.getByRole("heading", { name: COPY.stepDefine }),
    ).toBeVisible();
    await expect(page.getByText(COPY.validationSummary)).toBeVisible();
  });

  test("saves a first draft and returns to the listing with the created name", async ({
    page,
  }) => {
    const [connector] = loadConnectorFixture();
    const state = await installMockedBackend(page);
    await fillWizardToReview(page, connector);

    const createRequest = page.waitForRequest(
      (request) =>
        request.method() === "POST" &&
        new URL(request.url()).pathname.endsWith("/rag/data-sources"),
    );
    await page.getByRole("button", { name: COPY.saveDraft }).click();

    expect((await createRequest).postDataJSON()).toEqual(
      expectedCreatePayload(connector),
    );
    expect(state.mutationOrder).toEqual(["create"]);
    expect(state.transitionRequests).toEqual([]);
  });

  test("submits the complete data source for review and returns to the listing", async ({
    page,
  }) => {
    const [connector] = loadConnectorFixture();
    const state = await installMockedBackend(page);
    await fillWizardToReview(page, connector);

    // Register both waits before the click, so neither event can finish unseen.
    const transitionRequest = page.waitForRequest(
      (request) =>
        request.method() === "POST" &&
        new URL(request.url()).pathname.endsWith("/transition"),
    );
    const transitionResponse = page.waitForResponse((response) =>
      response.url().endsWith("/transition"),
    );
    await page.getByRole("button", { name: COPY.submitForReview }).click();

    expect((await transitionRequest).postDataJSON()).toEqual({
      status: "pending_review",
    });
    await transitionResponse;
    expect(state.mutationOrder).toEqual(["create", "transition"]);
  });

  test("keeps the user on review when the create request fails validation", async ({
    page,
  }) => {
    const [connector] = loadConnectorFixture();
    const state = await installMockedBackend(page, {
      create: {
        status: 422,
        body: {
          detail: [
            {
              type: "value_error",
              loc: ["body", "connector_values", "base_url"],
              msg: "Value error, URL must use HTTPS",
              input: "http://docs.example.com",
            },
          ],
        },
      },
    });
    await fillWizardToReview(page, connector);

    await page.getByRole("button", { name: COPY.submitForReview }).click();

    await expect(
      page.getByText("Value error, URL must use HTTPS"),
    ).toBeVisible();
    await expect(page).toHaveURL(CREATE_PAGE_URL);
    expect(state.mutationOrder).toEqual(["create"]);
    expect(state.transitionRequests).toEqual([]);
  });

  test("shows the failure when the submit transition is rejected after a successful save", async ({
    page,
  }) => {
    const [connector] = loadConnectorFixture();
    const state = await installMockedBackend(page, {
      transition: {
        status: 409,
        body: { detail: "Saved, but failed to submit for review" },
      },
    });
    await fillWizardToReview(page, connector);

    await page.getByRole("button", { name: COPY.submitForReview }).click();

    await expect(
      page.getByText("Saved, but failed to submit for review"),
    ).toBeVisible();
    expect(state.mutationOrder).toEqual(["create", "transition"]);
    await expect(page).toHaveURL(CREATE_PAGE_URL);
  });
});

test.describe("Add data source source systems", () => {
  const connectors = loadConnectorFixture();

  test("lists every configured source system in the picker", async ({
    page,
  }) => {
    await installMockedBackend(page);
    await page.goto(CREATE_PAGE_PATH);
    await page.getByLabel(COPY.nameLabel).fill(WIZARD_VALUES.name);
    await wizardNext(page).click();

    await page.getByRole("combobox", { name: "Source system" }).click();
    for (const connector of connectors) {
      await expect(
        page.getByRole("option", { name: connector.name }),
      ).toBeVisible();
    }
  });

  for (const connector of connectors) {
    test(`renders the fields declared by ${connector.name}`, async ({
      page,
    }) => {
      await installMockedBackend(page);
      await page.goto(CREATE_PAGE_PATH);
      await page.getByLabel(COPY.nameLabel).fill(WIZARD_VALUES.name);
      await wizardNext(page).click();

      await page.getByRole("combobox", { name: "Source system" }).click();
      await page.getByRole("option", { name: connector.name }).click();

      for (const field of connector.ui_config.fields as Array<{
        label: string;
        type: string;
      }>) {
        if (field.type === "display") {
          // Display values are shown as text, not as an input.
          await expect(
            page.getByText(field.label, { exact: true }),
          ).toBeVisible();
          continue;
        }
        await expect(
          page.getByText(field.label, { exact: true }).first(),
        ).toBeVisible();
      }
    });
  }
});

test.describe("Add data source field behaviour", () => {
  async function openSourceSystem(page: Page, name: string) {
    await installMockedBackend(page);
    await page.goto(CREATE_PAGE_PATH);
    await page.getByLabel(COPY.nameLabel).fill(WIZARD_VALUES.name);
    await wizardNext(page).click();
    await page.getByRole("combobox", { name: "Source system" }).click();
    await page.getByRole("option", { name: name }).click();
  }

  test("shows a connector-level display value without an input", async ({
    page,
  }) => {
    await openSourceSystem(page, "E2E ServiceNow KB");
    await expect(
      page.getByText("https://okta.service-now.com", { exact: true }),
    ).toBeVisible();
    await expect(page.getByLabel("ServiceNow Instance")).toHaveCount(0);
  });

  test("accepts a typed value outside the ServiceNow article type list", async ({
    page,
  }) => {
    await openSourceSystem(page, "E2E ServiceNow KB");
    const articleTypes = page.getByRole("combobox", { name: "Article Types" });
    await articleTypes.click();
    await articleTypes.fill("custom_article_type");
    await page.keyboard.press("Enter");
    // The added value shows as a chip and as a checked row in the open list.
    await expect(
      page.getByRole("button", { name: "custom_article_type" }),
    ).toBeVisible();
    await expect(
      page.getByRole("option", { name: "custom_article_type" }),
    ).toHaveAttribute("aria-selected", "true");
  });

  test("offers only the listed options for a non-custom Salesforce multiselect", async ({
    page,
  }) => {
    await openSourceSystem(page, "E2E Salesforce KB");
    await page.getByLabel("Object Types").click();
    await expect(
      page.getByRole("option", { name: "Support Cases" }),
    ).toBeVisible();
    await expect(
      page.getByRole("option", { name: "Knowledge Articles" }),
    ).toBeVisible();
    await expect(
      page.getByRole("option", { name: "custom_object" }),
    ).toHaveCount(0);
  });

  test("blocks Next until a required Google Drive folder ID is entered", async ({
    page,
  }) => {
    await openSourceSystem(page, "E2E Google Drive");
    await wizardNext(page).click();
    await expect(
      page.getByText("At least one folder ID is required"),
    ).toBeVisible();
  });

  test("blocks a Confluence space list above its maximum", async ({ page }) => {
    await openSourceSystem(page, "E2E Confluence");
    const spaces = ["A", "B", "C", "D", "E", "F"];
    for (const space of spaces) {
      await page.getByLabel("Space Keys").fill(space);
      await addEntryToBulkList(page, "Space Keys");
    }
    await wizardNext(page).click();
    await expect(page.getByText(/can have at most 5 item/i)).toBeVisible();
  });
});
