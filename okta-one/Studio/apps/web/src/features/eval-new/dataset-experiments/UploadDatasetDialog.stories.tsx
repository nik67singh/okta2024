import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/nextjs";
import { expect, userEvent, within, waitFor } from "storybook/test";
import { Button } from "@okta/odyssey-react-mui";
import { http, HttpResponse, delay } from "msw";
import { UploadDatasetDialog } from "./UploadDatasetDialog";
import { translate as t } from "@/locales/translator";
import { storyText } from "../../../../.storybook/labels";
function Example() {
  const [open, setOpen] = useState(false);
  const [uploaded, setUploaded] = useState(false);
  return (
    <>
      <Button
        label={t("studio.evalNew.uploadDataset")}
        variant="primary"
        onClick={() => setOpen(true)}
      />
      {open && (
        <UploadDatasetDialog
          canUpload
          onClose={() => setOpen(false)}
          onUploaded={() => {
            setUploaded(true);
            setOpen(false);
          }}
        />
      )}
      {uploaded && <p role="status">{storyText("uploaded")}</p>}
    </>
  );
}
async function open(canvasElement: HTMLElement) {
  const page = within(canvasElement.ownerDocument.body);
  await userEvent.click(within(canvasElement).getByRole("button"));
  return within(await page.findByRole("dialog"));
}
async function fill(canvasElement: HTMLElement) {
  const dialog = await open(canvasElement);
  await userEvent.type(
    dialog.getByRole("textbox", { name: /Dataset name/i }),
    "Story dataset",
  );
  const input =
    canvasElement.ownerDocument.querySelector<HTMLInputElement>(
      'input[type="file"]',
    )!;
  await userEvent.upload(
    input,
    new File(
      [
        "input,expected_output,expected_skill\nReset password,Open settings,Support",
      ],
      "golden.csv",
      { type: "text/csv" },
    ),
  );
  await waitFor(() =>
    expect(
      dialog.getByRole("button", { name: "Upload the dataset" }),
    ).not.toHaveAttribute("aria-disabled", "true"),
  );
  return dialog;
}
const success = () =>
  HttpResponse.json({
    dataset_id: "story-dataset",
    name: "Story dataset",
    examples_created: 1,
  });
const meta = {
  title: "Studio/Evaluation/DatasetUpload",
  component: Example,
  parameters: {
    a11y: { test: "error" },
    msw: {
      handlers: {
        upload: [http.post("/api/studio/eval/datasets/upload", success)],
      },
    },
  },
} satisfies Meta<typeof Example>;
export default meta;
type Story = StoryObj<typeof meta>;
export const RequiredFields: Story = {
  play: async ({ canvasElement }) => {
    const dialog = await open(canvasElement);
    await expect(
      dialog.getByRole("button", { name: "Upload the dataset" }),
    ).toHaveAttribute("aria-disabled", "true");
    await expect(
      dialog.getByRole("textbox", { name: /Dataset name/i }),
    ).toBeRequired();
  },
};
export const SelectedFile: Story = {
  play: async ({ canvasElement }) => {
    await fill(canvasElement);
  },
};
export const InvalidFile: Story = {
  play: async ({ canvasElement }) => {
    await open(canvasElement);
    const input =
      canvasElement.ownerDocument.querySelector<HTMLInputElement>(
        'input[type="file"]',
      )!;
    await userEvent.upload(
      input,
      new File(["invalid"], "invalid.txt", { type: "text/plain" }),
      { applyAccept: false },
    );
    await expect(
      within(canvasElement.ownerDocument.body).getByRole("button", {
        name: "Upload the dataset",
      }),
    ).toHaveAttribute("aria-disabled", "true");
  },
};
export const UnsupportedColumns: Story = {
  play: async ({ canvasElement }) => {
    const dialog = await open(canvasElement);
    await userEvent.type(
      dialog.getByRole("textbox", { name: /Dataset name/i }),
      "Story dataset",
    );
    const input =
      canvasElement.ownerDocument.querySelector<HTMLInputElement>(
        'input[type="file"]',
      )!;
    await userEvent.upload(
      input,
      new File(
        ["input,expected_output,country\nReset password,Open settings,US"],
        "country.csv",
        { type: "text/csv" },
      ),
    );
    await waitFor(() =>
      expect(dialog.getByRole("status")).toHaveTextContent(
        "Unsupported columns: country.",
      ),
    );
    await expect(
      dialog.getByRole("button", { name: "Upload the dataset" }),
    ).toHaveAttribute("aria-disabled", "true");
  },
};
export const Submitting: Story = {
  parameters: {
    msw: {
      handlers: {
        upload: [
          http.post("/api/studio/eval/datasets/upload", async () => {
            await delay("infinite");
            return success();
          }),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const dialog = await fill(canvasElement);
    await userEvent.click(
      dialog.getByRole("button", { name: "Upload the dataset" }),
    );
  },
};
export const Success: Story = {
  play: async ({ canvasElement }) => {
    const dialog = await fill(canvasElement);
    await userEvent.click(
      dialog.getByRole("button", { name: "Upload the dataset" }),
    );
    await expect(
      await within(canvasElement).findByRole("status"),
    ).toHaveTextContent(storyText("uploaded"));
  },
};
export const FailureAndRetry: Story = {
  parameters: {
    msw: {
      handlers: {
        upload: [
          http.post(
            "/api/studio/eval/datasets/upload",
            () => HttpResponse.json({ detail: "Unavailable" }, { status: 500 }),
            { once: true },
          ),
          http.post("/api/studio/eval/datasets/upload", success),
        ],
      },
    },
  },
  play: async ({ canvasElement }) => {
    const dialog = await fill(canvasElement);
    await userEvent.click(
      dialog.getByRole("button", { name: "Upload the dataset" }),
    );
    await expect(await dialog.findByRole("alert")).toBeVisible();
    await expect(
      dialog.getByRole("textbox", { name: /Dataset name/i }),
    ).toHaveValue("Story dataset");
    await userEvent.click(dialog.getByRole("button", { name: /retry/i }));
    await expect(
      await within(canvasElement).findByRole("status"),
    ).toHaveTextContent(storyText("uploaded"));
  },
};
