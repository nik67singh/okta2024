import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { translationOverrides } from "@/locales";
import {
  apiClient,
  StudioApiError,
  type UploadedDataset,
} from "@/lib/apiClient";
import { UploadDatasetDialog } from "./UploadDatasetDialog";
import { validateFile } from "./validate-file";

jest.mock("@langchain/langgraph-sdk", () => ({ Client: jest.fn() }));
jest.mock("./validate-file", () => ({ validateFile: jest.fn() }));
const upload = jest.spyOn(apiClient.eval, "uploadDataset");
const dataset = {
  id: "dataset",
  name: "New dataset",
  description: "",
  example_count: 1,
  uploaded_by: "user@okta.com",
  uploaded_at: "2026-09-24T00:00:00Z",
};

function setup(canUpload = true) {
  const close = jest.fn();
  const uploaded = jest.fn();
  const view = render(
    <OdysseyProvider translationOverrides={translationOverrides}>
      <UploadDatasetDialog
        canUpload={canUpload}
        onClose={close}
        onUploaded={uploaded}
      />
    </OdysseyProvider>,
  );
  const input = () =>
    document.querySelector('input[type="file"]') as HTMLInputElement;
  return {
    ...view,
    input,
    close,
    uploaded,
    user: userEvent.setup(),
    submit: () => screen.getByRole("button", { name: "Upload the dataset" }),
  };
}

beforeEach(() => {
  upload.mockReset().mockResolvedValue(dataset);
  jest
    .mocked(validateFile)
    .mockReset()
    .mockImplementation((file, done) => {
      done(file.size ? { count: 1 } : { count: 0, code: "EMPTY_FILE" });
      return jest.fn();
    });
});

it("focuses the name, exposes template and blocks invalid files and missing permission", async () => {
  const { user, input, submit } = setup(false);
  const name = screen.getByRole("textbox", { name: "Dataset name (required)" });
  expect(name).toHaveFocus();
  expect(name).toBeRequired();
  expect(
    screen.getByRole("link", { name: "Download CSV template" }),
  ).toHaveAttribute("download", "golden-dataset.csv");
  expect(
    screen.getByText("Click to select a CSV file or drag and drop"),
  ).toBeVisible();
  expect(
    screen.queryByText("Drag and drop files here or click to add files"),
  ).not.toBeInTheDocument();
  await user.type(name, "Name");
  fireEvent.change(input(), {
    target: { files: [new File(["x"], "wrong.txt")] },
  });
  expect(
    screen.getByRole("button", { name: "Replace" }),
  ).toHaveAccessibleDescription(/Select a CSV file\./);
  expect(screen.getByRole("status")).toHaveTextContent("Select a CSV file.");
  fireEvent.change(input(), { target: { files: [new File([], "empty.csv")] } });
  expect(screen.getByRole("status")).toHaveTextContent(
    "This CSV has no questions.",
  );
  fireEvent.change(input(), {
    target: { files: [new File(["input,expected_output\na,b"], "valid.csv")] },
  });
  fireEvent.click(submit());
  expect(upload).not.toHaveBeenCalled();
});

it("replaces and removes the selected file without changing validation", async () => {
  const { user, input, submit } = setup();
  await user.type(
    screen.getByRole("textbox", { name: "Dataset name (required)" }),
    "Name",
  );
  fireEvent.change(input(), {
    target: { files: [new File(["input,expected_output\na,b"], "first.csv")] },
  });
  expect(screen.getByText("first.csv")).toBeVisible();
  expect(screen.getByRole("button", { name: "Replace" })).toHaveFocus();
  const picker = jest.spyOn(input(), "click");
  await user.click(screen.getByRole("button", { name: "Replace" }));
  expect(picker).toHaveBeenCalledTimes(1);
  fireEvent.change(input(), {
    target: { files: [new File(["input,expected_output\nc,d"], "second.csv")] },
  });
  expect(screen.queryByText("first.csv")).not.toBeInTheDocument();
  expect(screen.getByText("second.csv")).toBeVisible();
  expect(screen.getByRole("button", { name: "Replace" })).toHaveFocus();
  expect(submit()).toBeEnabled();
  await user.click(screen.getByRole("button", { name: "Remove" }));
  expect(screen.queryByText("second.csv")).not.toBeInTheDocument();
  expect(input()).toHaveFocus();
  expect(submit()).toHaveAttribute("aria-disabled", "true");
});

it.each(["DATASET_NAME_TAKEN", "BLANK_REQUIRED_CELLS"])(
  "clears %s only when its field changes",
  async (code) => {
    upload.mockRejectedValueOnce(
      new StudioApiError(400, "Invalid upload", {} as Response, {
        detail: { code },
      }),
    );
    const { user, input, submit } = setup();
    const name = screen.getByRole("textbox", {
      name: "Dataset name (required)",
    });
    const file = () => new File(["input,expected_output\na,b"], "valid.csv");
    await user.type(name, "Name");
    fireEvent.change(input(), { target: { files: [file()] } });
    await user.click(submit());
    await waitFor(() =>
      expect(submit()).toHaveAttribute("aria-disabled", "true"),
    );
    await user.type(
      screen.getByRole("textbox", { name: /Description/ }),
      "Updated",
    );
    expect(submit()).toHaveAttribute("aria-disabled", "true");
    if (code === "DATASET_NAME_TAKEN") {
      fireEvent.change(input(), { target: { files: [file()] } });
      expect(submit()).toHaveAttribute("aria-disabled", "true");
      await user.type(name, " new");
    } else {
      await user.type(name, " new");
      expect(submit()).toHaveAttribute("aria-disabled", "true");
      fireEvent.change(input(), { target: { files: [file()] } });
    }
    expect(submit()).toHaveAttribute("aria-disabled", "false");
    expect(upload).toHaveBeenCalledTimes(1);
  },
);

it("names the unsupported columns found in the file and blocks the upload (BTGAI-3771)", async () => {
  jest.mocked(validateFile).mockImplementation((_file, done) => {
    done({ count: 1, code: "UNSUPPORTED_COLUMNS", unsupported: ["country"] });
    return jest.fn();
  });
  const { user, input, submit } = setup();
  await user.type(
    screen.getByRole("textbox", { name: "Dataset name (required)" }),
    "Name",
  );
  fireEvent.change(input(), {
    target: { files: [new File(["x"], "country.csv")] },
  });

  expect(screen.getByRole("status")).toHaveTextContent(
    "Unsupported columns: country.",
  );
  fireEvent.click(submit());
  expect(upload).not.toHaveBeenCalled();
});

it("shows the unsupported columns the server found when it rejects the file", async () => {
  upload.mockRejectedValueOnce(
    new StudioApiError(400, "Invalid upload", {} as Response, {
      detail: {
        code: "UNSUPPORTED_COLUMNS",
        unsupported_columns: ["country", "notes"],
      },
    }),
  );
  const { user, input, submit } = setup();
  await user.type(
    screen.getByRole("textbox", { name: "Dataset name (required)" }),
    "Name",
  );
  fireEvent.change(input(), {
    target: { files: [new File(["input,expected_output\na,b"], "valid.csv")] },
  });
  await user.click(submit());

  await waitFor(() =>
    expect(screen.getByRole("status")).toHaveTextContent(
      "Unsupported columns: country, notes.",
    ),
  );
});

it("retains failed inputs for retry and returns server-confirmed metadata", async () => {
  upload.mockRejectedValueOnce(new Error("Network failure"));
  const { user, input, submit, uploaded } = setup();
  await user.type(
    screen.getByRole("textbox", { name: "Dataset name (required)" }),
    "  New dataset  ",
  );
  const file = new File(["input,expected_output\na,b"], "valid.csv");
  fireEvent.change(input(), { target: { files: [file] } });
  await user.click(submit());
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The dataset couldn't be uploaded.",
  );
  expect(
    screen.getByRole("textbox", { name: "Dataset name (required)" }),
  ).toHaveValue("  New dataset  ");
  await user.click(screen.getByRole("button", { name: "Retry upload" }));
  await waitFor(() => expect(uploaded).toHaveBeenCalledWith(dataset));
  expect(upload).toHaveBeenLastCalledWith(
    {
      name: "New dataset",
      description: "",
      file,
    },
    expect.any(AbortSignal),
  );
});

it("blocks duplicate submits and dismissal while the existing API upload is pending", async () => {
  let resolve!: (value: UploadedDataset) => void;
  upload.mockImplementation(
    () =>
      new Promise((done) => {
        resolve = done;
      }),
  );
  const { user, input, submit, close, uploaded } = setup();
  await user.type(
    screen.getByRole("textbox", { name: "Dataset name (required)" }),
    "New dataset",
  );
  fireEvent.change(input(), {
    target: { files: [new File(["a,b"], "valid.csv")] },
  });
  fireEvent.click(submit());
  fireEvent.click(screen.getByRole("button", { name: "Uploading..." }));
  await waitFor(() => expect(upload).toHaveBeenCalledTimes(1));
  await user.keyboard("{Escape}");
  expect(close).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "Cancel" })).toHaveAttribute(
    "aria-disabled",
    "true",
  );
  await act(async () => resolve(dataset));
  expect(uploaded).toHaveBeenCalledWith(dataset);
});

it("terminates obsolete validation and ignores late results after replacement", async () => {
  const callbacks: Array<Parameters<typeof validateFile>[1]> = [];
  const stop = jest.fn();
  jest.mocked(validateFile).mockImplementation((_file, done) => {
    callbacks.push(done);
    return stop;
  });
  const { input, unmount } = setup();
  fireEvent.change(input(), {
    target: { files: [new File(["a"], "old.csv")] },
  });
  fireEvent.change(input(), {
    target: { files: [new File(["b"], "new.csv")] },
  });
  expect(stop).toHaveBeenCalledTimes(1);
  act(() => callbacks[0]({ count: 0, code: "EMPTY_FILE" }));
  expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  act(() => callbacks[1]({ count: 1 }));
  expect(screen.getByText(/1 questions/)).toBeVisible();
  unmount();
  expect(stop).toHaveBeenCalledTimes(2);
});
