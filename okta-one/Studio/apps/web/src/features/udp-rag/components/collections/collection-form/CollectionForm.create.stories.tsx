import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, waitFor, within, fn } from "storybook/test";
import { http, HttpResponse } from "msw";
import { getRouter } from "@storybook/nextjs/navigation.mock";
import { CollectionForm } from ".";
import { policies, session } from "../../../../../../.storybook/fixtures";
import { collectionTranslations as t } from "../translations";

// The data sources table opens on "My data sources", and the default Storybook
// access response owns nothing, so own the fixture sources for the table to
// list them.
const accessHandler = (ownedDataSourceIds: string[]) =>
  http.get("/api/rbac/access", () =>
    HttpResponse.json({
      email: session.user.email,
      isSuperAdmin: true,
      ownership: { udp_data_source: ownedDataSourceIds },
      policies,
    }),
  );

// The row checkbox is Odyssey's own and carries no per-row name, so find the
// row by its text and take the checkbox inside it.
const rowCheckbox = async (canvas: ReturnType<typeof within>, name: string) =>
  within(
    (await canvas.findByText(name)).closest("tr") as HTMLElement,
  ).getByRole("checkbox");

const submitted = fn();
const createHandler = http.post(
  "/api/studio/rag/collections",
  async ({ request }) => {
    const payload = await request.json();
    submitted(payload);
    return HttpResponse.json({ id: "collection-1", ...(payload as object) });
  },
);

const transitionHandler = http.post(
  "/api/studio/rag/collections/:id/transition",
  () => HttpResponse.json({ id: "collection-1", status: "active" }),
);

const failingCreateHandler = http.post("/api/studio/rag/collections", () =>
  HttpResponse.json(
    { detail: "Collection storage is unavailable" },
    { status: 500 },
  ),
);

const failingTransitionHandler = http.post(
  "/api/studio/rag/collections/:id/transition",
  () =>
    HttpResponse.json(
      { detail: "Linked data source is not active" },
      { status: 409 },
    ),
);

const dataSourcesHandler = http.get("/api/studio/rag/data-sources", () =>
  HttpResponse.json([
    {
      description: "HR policies",
      id: "data-source-1",
      name: "HR Knowledge",
      owners: ["owner@okta.com"],
      status: "active",
      updated_at: "2026-06-28T00:00:00Z",
    },
  ]),
);

const meta = {
  title: "Studio/UDP RAG/Collections/Create",
  component: CollectionForm,
  parameters: {
    a11y: { test: "error" },
    nextjs: { navigation: { pathname: "/udp-rag/collections/new" } },
    msw: {
      handlers: {
        collectionMutations: [createHandler, transitionHandler],
        // The default GET /api/studio/rag/data-sources handler (returns [])
        // is in the `collections` group of .storybook/feature-handlers.ts, so
        // override that group, as the README describes.
        collections: [dataSourcesHandler],
        access: [accessHandler(["data-source-1"])],
      },
    },
  },
} satisfies Meta<typeof CollectionForm>;
export default meta;
type Story = StoryObj<typeof meta>;

// The shared Storybook session (.storybook/fixtures.ts) uses builder@example.test,
// which fails DefineOwnershipStep's isOktaEmail check, so no primary owner auto-adds.
// Add one through the real AddOwnersDialog flow instead, same as
// EditExpertAgent.stories.tsx's Ownership story: the default users/search MSW
// handler (.storybook/feature-handlers.ts) returns "Synthetic Owner"
// <storybook.synthetic@okta.com>, a valid @okta.com fixture.
async function addOwner(canvasElement: HTMLElement) {
  const page = within(canvasElement.ownerDocument.body);
  await userEvent.click(
    within(canvasElement).getByRole("button", { name: t.owners.add() }),
  );
  const dialog = await page.findByRole("dialog");
  await userEvent.type(within(dialog).getByRole("combobox"), "Synthetic");
  await userEvent.click(
    await page.findByRole("option", { name: /Synthetic Owner/ }),
  );
  await userEvent.click(
    within(dialog).getByRole("button", { name: "Add owners" }),
  );
  await waitFor(() =>
    expect(page.queryByRole("dialog")).not.toBeInTheDocument(),
  );
}

// Name, description, and an owner are the full set required to save a draft -
// no data source selection, since the create API accepts an empty
// data_source_ids list.
async function fillDraftFields(canvasElement: HTMLElement) {
  const canvas = within(canvasElement);
  await userEvent.type(
    await canvas.findByRole("textbox", { name: t.fields.name() }),
    "nexus-knowledge-base",
  );
  await userEvent.type(
    canvas.getByRole("textbox", { name: t.fields.description() }),
    "What data does this source contain?",
  );
  await addOwner(canvasElement);
}

// Creating a collection additionally requires a selected data source.
async function fillCreateFields(canvasElement: HTMLElement) {
  const canvas = within(canvasElement);
  await fillDraftFields(canvasElement);
  await userEvent.click(await rowCheckbox(canvas, "HR Knowledge"));
}

export const Setup: Story = {};

// Odyssey marks a disabled button with aria-disabled="true" and does not set
// the native disabled attribute, so toBeDisabled()/toBeEnabled() cannot see it.
const isActionDisabled = (button: HTMLElement) =>
  expect(button).toHaveAttribute("aria-disabled", "true");
const isActionEnabled = (button: HTMLElement) =>
  expect(button).not.toHaveAttribute("aria-disabled", "true");

export const RequiredValidation: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const createButton = await canvas.findByRole("button", {
      name: t.actions.createCollection(),
    });
    const saveDraftButton = canvas.getByRole("button", {
      name: t.actions.saveAsDraft(),
    });
    await isActionDisabled(createButton);
    await isActionDisabled(saveDraftButton);

    await userEvent.type(
      canvas.getByRole("textbox", { name: t.fields.name() }),
      "nexus-knowledge-base",
    );
    await userEvent.type(
      canvas.getByRole("textbox", { name: t.fields.description() }),
      "What data does this source contain?",
    );
    await isActionDisabled(createButton);
    await isActionDisabled(saveDraftButton);

    await addOwner(canvasElement);
    // Save as draft only needs name, description, and an owner - no data source
    // is required, since the create API accepts an empty data_source_ids list.
    await isActionDisabled(createButton);
    await waitFor(() => isActionEnabled(saveDraftButton));

    await userEvent.click(await rowCheckbox(canvas, "HR Knowledge"));
    await waitFor(() => isActionEnabled(createButton));
    await isActionEnabled(saveDraftButton);
  },
};

export const SaveAsDraft: Story = {
  beforeEach: () => {
    submitted.mockClear();
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await fillDraftFields(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.saveAsDraft() }),
    );
    await waitFor(() =>
      expect(submitted).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "nexus-knowledge-base",
          data_source_ids: [],
        }),
      ),
    );
    await waitFor(() =>
      expect(getRouter().push).toHaveBeenCalledWith(
        expect.stringContaining("/udp-rag?"),
      ),
    );
    const [pushedUrl] = getRouter().push.mock.calls.at(-1) ?? [];
    await expect(pushedUrl).toContain("tab=collections");
    await expect(pushedUrl).toContain(
      `collection-name=${encodeURIComponent("nexus-knowledge-base")}`,
    );
  },
};

export const Submission: Story = {
  beforeEach: () => {
    submitted.mockClear();
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await fillCreateFields(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.createCollection() }),
    );
    await waitFor(() =>
      expect(submitted).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "nexus-knowledge-base",
          data_source_ids: ["data-source-1"],
        }),
      ),
    );
    await waitFor(() =>
      expect(getRouter().push).toHaveBeenCalledWith(
        expect.stringContaining("/udp-rag?"),
      ),
    );
    const [pushedUrl] = getRouter().push.mock.calls.at(-1) ?? [];
    await expect(pushedUrl).toContain("tab=collections");
    await expect(pushedUrl).toContain(
      `collection-name=${encodeURIComponent("nexus-knowledge-base")}`,
    );
  },
};

export const Owners: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByRole("heading", { name: /^Owners/ }),
    ).toBeVisible();
    await expect(
      canvas.getByRole("button", { name: t.owners.add() }),
    ).toBeVisible();
  },
};

// The error toast renders outside the story canvas, so look it up on the body.
function errorToast(canvasElement: HTMLElement) {
  return within(canvasElement.ownerDocument.body).findByRole("alert");
}

export const SaveFailed: Story = {
  parameters: {
    msw: { handlers: { collectionMutations: [failingCreateHandler] } },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await fillDraftFields(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.saveAsDraft() }),
    );
    await expect(await errorToast(canvasElement)).toHaveTextContent(
      /Collection storage is unavailable/,
    );
    await expect(getRouter().push).not.toHaveBeenCalled();
    // The form stays usable so the user can try again.
    await waitFor(() =>
      expect(
        canvas.getByRole("button", { name: t.actions.saveAsDraft() }),
      ).not.toHaveAttribute("aria-disabled", "true"),
    );
  },
};

export const SubmitFailed: Story = {
  beforeEach: () => {
    submitted.mockClear();
  },
  parameters: {
    msw: {
      handlers: {
        collectionMutations: [createHandler, failingTransitionHandler],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await fillCreateFields(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.createCollection() }),
    );
    // The draft is created before the transition is attempted.
    await waitFor(() => expect(submitted).toHaveBeenCalledTimes(1));
    await expect(await errorToast(canvasElement)).toHaveTextContent(
      /Linked data source is not active/,
    );
    await expect(getRouter().push).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(
        canvas.getByRole("button", { name: t.actions.createCollection() }),
      ).not.toHaveAttribute("aria-disabled", "true"),
    );
  },
};

export const EmptyDataSources: Story = {
  parameters: {
    msw: {
      handlers: {
        collections: [
          http.get("/api/studio/rag/data-sources", () => HttpResponse.json([])),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByText("No data sources available"),
    ).toBeVisible();
    // The Owners table has its own checkboxes, so scope the query to the data
    // sources section, found through its heading.
    const heading = await canvas.findByRole("heading", {
      name: /^Data sources/,
    });
    const section = within(heading.parentElement?.parentElement as HTMLElement);
    await expect(section.queryByRole("checkbox")).not.toBeInTheDocument();
  },
};

// Eight rows, so the picker (five per page) has a second page.
const manyDataSources = Array.from({ length: 8 }, (_, index) => ({
  description: `Description ${index + 1}`,
  id: `data-source-${index + 1}`,
  name: `Source ${String(index + 1).padStart(2, "0")}`,
  owners: ["owner@okta.com"],
  status: "active",
  updated_at: `2026-06-${String(28 - index).padStart(2, "0")}T00:00:00Z`,
}));

export const ManyDataSources: Story = {
  parameters: {
    msw: {
      handlers: {
        access: [accessHandler(manyDataSources.map(({ id }) => id))],
        collections: [
          http.get("/api/studio/rag/data-sources", () =>
            HttpResponse.json(manyDataSources),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    // The Owners table has its own "Next page" button, so scope every query to
    // the data sources section. It is found through its heading: the Odyssey
    // Box that wraps the section does not render a data-testid.
    const heading = await within(canvasElement).findByRole("heading", {
      name: /^Data sources/,
    });
    const section = within(heading.parentElement?.parentElement as HTMLElement);
    await expect(await section.findByText("Source 01")).toBeVisible();
    await expect(section.queryByText("Source 08")).not.toBeInTheDocument();

    await userEvent.click(section.getByRole("button", { name: "Next page" }));
    await expect(await section.findByText("Source 08")).toBeVisible();
    await expect(section.queryByText("Source 01")).not.toBeInTheDocument();
  },
};

export const ContentAndSourceColumns: Story = {
  parameters: {
    msw: {
      handlers: {
        access: [accessHandler(["with-documents", "without-documents"])],
        collections: [
          http.get("/api/studio/rag/data-sources", () =>
            HttpResponse.json([
              {
                connector_type: "google_drive",
                description: "Has documents",
                id: "with-documents",
                name: "Source with documents",
                owners: ["owner@okta.com"],
                status: "active",
                total_documents: 12,
                updated_at: "2026-06-28T00:00:00Z",
              },
              {
                description: "No documents yet",
                id: "without-documents",
                name: "Source without documents",
                owners: ["owner@okta.com"],
                status: "active",
                total_documents: 0,
                updated_at: "2026-06-27T00:00:00Z",
              },
            ]),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const withDocuments = within(
      (await canvas.findByText("Source with documents")).closest(
        "tr",
      ) as HTMLElement,
    );
    // The count links to the source's documents page, like the dashboard table.
    await expect(
      withDocuments.getByRole("link", { name: "12" }),
    ).toHaveAttribute("href", "/udp-rag/sources/with-documents/documents");
    // The connector type is shown in a readable form.
    await expect(withDocuments.getByText("Google Drive")).toBeVisible();

    const withoutDocuments = within(
      canvas.getByText("Source without documents").closest("tr") as HTMLElement,
    );
    await expect(withoutDocuments.queryByRole("link")).not.toBeInTheDocument();
    // A source with no connector type shows the dashboard's "Unknown" text in
    // the Source column (the last-updated date is present, so it is the only
    // cell that says so).
    await expect(withoutDocuments.getByText("Unknown")).toBeVisible();
  },
};

export const DataSourcesLoadError: Story = {
  parameters: {
    msw: {
      handlers: {
        collections: [
          http.get("/api/studio/rag/data-sources", () =>
            HttpResponse.json(
              { detail: "Data sources are unavailable" },
              { status: 500 },
            ),
          ),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(
      await canvas.findByText("Unable to load data sources."),
    ).toBeVisible();

    await userEvent.click(
      canvas.getByRole("button", { name: "Dismiss error" }),
    );
    await waitFor(() =>
      expect(
        canvas.queryByText("Unable to load data sources."),
      ).not.toBeInTheDocument(),
    );
  },
};
