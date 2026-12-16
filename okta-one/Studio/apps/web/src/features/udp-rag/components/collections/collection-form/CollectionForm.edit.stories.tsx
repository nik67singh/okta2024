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
const updateHandler = http.patch(
  "/api/studio/rag/collections/:id",
  async ({ request }) => {
    const payload = await request.json();
    submitted(payload);
    return HttpResponse.json({ id: "collection-1", ...(payload as object) });
  },
);

const transitioned = fn();
const transitionHandler = http.post(
  "/api/studio/rag/collections/:id/transition",
  async ({ request }) => {
    transitioned(await request.json());
    return HttpResponse.json({ id: "collection-1", status: "pending_review" });
  },
);

const failingUpdateHandler = http.patch("/api/studio/rag/collections/:id", () =>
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

const initialData = {
  id: "collection-1",
  description: "Existing HR knowledge collection",
  name: "HR Collection",
  owners: [
    { email: "owner@okta.com", id: "owner-1", isCreator: true, name: "Owner" },
  ],
  selectedDataSourceIds: [],
};

const meta = {
  title: "Studio/UDP RAG/Collections/Edit",
  component: CollectionForm,
  args: { initialData, mode: "edit" },
  parameters: {
    a11y: { test: "error" },
    nextjs: {
      navigation: { pathname: "/udp-rag/collections/collection-1/edit" },
    },
    msw: {
      handlers: {
        collectionMutations: [updateHandler, transitionHandler],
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

export const Setup: Story = {};

export const SaveAsDraft: Story = {
  beforeEach: () => {
    submitted.mockClear();
    transitioned.mockClear();
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.saveAsDraft() }),
    );
    await waitFor(() =>
      expect(submitted).toHaveBeenCalledWith(
        expect.objectContaining({ name: "HR Collection" }),
      ),
    );
    await waitFor(() =>
      expect(getRouter().push).toHaveBeenCalledWith(
        expect.stringContaining("/udp-rag?"),
      ),
    );
    const [pushedUrl] = getRouter().push.mock.calls.at(-1) ?? [];
    await expect(pushedUrl).toContain("tab=collections");
    await expect(transitioned).not.toHaveBeenCalled();
  },
};

export const EditCollectionSubmit: Story = {
  beforeEach: () => {
    submitted.mockClear();
    transitioned.mockClear();
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(await rowCheckbox(canvas, "HR Knowledge"));
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.editCollection() }),
    );
    await waitFor(() =>
      expect(submitted).toHaveBeenCalledWith(
        expect.objectContaining({
          name: "HR Collection",
          data_source_ids: ["data-source-1"],
        }),
      ),
    );
    await waitFor(() =>
      expect(transitioned).toHaveBeenCalledWith({ status: "pending_review" }),
    );
    await waitFor(() =>
      expect(getRouter().push).toHaveBeenCalledWith(
        expect.stringContaining("/udp-rag?"),
      ),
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
    msw: { handlers: { collectionMutations: [failingUpdateHandler] } },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.saveAsDraft() }),
    );
    await expect(await errorToast(canvasElement)).toHaveTextContent(
      /Collection storage is unavailable/,
    );
    await expect(getRouter().push).not.toHaveBeenCalled();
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
        collectionMutations: [updateHandler, failingTransitionHandler],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    // Edit collection stays disabled until a data source is selected.
    await userEvent.click(await rowCheckbox(canvas, "HR Knowledge"));
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.editCollection() }),
    );
    // The collection is saved before the transition is attempted.
    await waitFor(() => expect(submitted).toHaveBeenCalledTimes(1));
    await expect(await errorToast(canvasElement)).toHaveTextContent(
      /Linked data source is not active/,
    );
    await expect(getRouter().push).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(
        canvas.getByRole("button", { name: t.actions.editCollection() }),
      ).not.toHaveAttribute("aria-disabled", "true"),
    );
  },
};

export const PreselectedDataSources: Story = {
  args: {
    initialData: { ...initialData, selectedDataSourceIds: ["data-source-1"] },
  },
  beforeEach: () => {
    submitted.mockClear();
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await expect(await rowCheckbox(canvas, "HR Knowledge")).toBeChecked();
    await userEvent.click(
      canvas.getByRole("button", { name: t.actions.saveAsDraft() }),
    );
    // Linked sources are kept when the collection is saved unchanged.
    await waitFor(() =>
      expect(submitted).toHaveBeenCalledWith(
        expect.objectContaining({ data_source_ids: ["data-source-1"] }),
      ),
    );
  },
};
