import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { OdysseyProvider } from "@okta/odyssey-react-mui";
import { DatasetQuestions } from "./DatasetQuestions";

const mockQuestions = jest.fn();
jest.mock("@/lib/apiClient", () => ({
  apiClient: {
    eval: { questions: (...args: unknown[]) => mockQuestions(...args) },
  },
}));

beforeEach(() => mockQuestions.mockReset());

const renderQuestions = () =>
  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <OdysseyProvider>
        <DatasetQuestions datasetId="dataset" />
      </OdysseyProvider>
    </QueryClientProvider>,
  );

it("shows all questions with searchable ten-row pagination and truncated text tooltip", async () => {
  mockQuestions.mockImplementation(
    async ({ params }: { params: { offset: number } }) =>
      params.offset === 0
        ? Array.from({ length: 100 }, (_, index) => ({
            id: String(index),
            inputs: {
              messages: [
                {
                  content:
                    index === 0 ? "Long text ".repeat(50) : `Question ${index}`,
                },
              ],
            },
            outputs: { expected_answer: "Answer" },
            metadata: { expected_skill: "Support" },
          }))
        : [{ id: "last", inputs: { question: "Unique last question" } }],
  );
  const { container } = renderQuestions();
  expect(await screen.findByText("Question 1")).toBeVisible();
  expect(
    screen.getByRole("button", { name: "Download questions" }),
  ).toBeVisible();
  const longQuestion = "Long text ".repeat(50);
  const question = screen.getByText(longQuestion.trim());
  expect(container.querySelector("details")).toBeNull();
  expect(question).toHaveClass("trigger");
  fireEvent.mouseOver(question);
  expect(await screen.findByRole("tooltip")).toHaveTextContent(
    longQuestion.trim(),
  );
  expect(mockQuestions).toHaveBeenCalledWith(
    expect.objectContaining({
      datasetId: "dataset",
      params: { offset: 100, limit: 100 },
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Next page" }));
  expect(await screen.findByText("Question 10")).toBeVisible();
  fireEvent.change(screen.getByRole("searchbox"), {
    target: { value: "Unique last" },
  });
  expect(await screen.findByText("Unique last question")).toBeVisible();
  await waitFor(() =>
    expect(screen.queryByText("Question 10")).not.toBeInTheDocument(),
  );
});

it("shows the empty state", async () => {
  mockQuestions.mockResolvedValue([]);
  renderQuestions();
  expect(
    await screen.findByText("No questions in this dataset."),
  ).toBeVisible();
});

it("centers missing question, answer, and skill values", async () => {
  mockQuestions.mockResolvedValue([{ id: "blank" }]);
  renderQuestions();
  const placeholders = await screen.findAllByText("-");
  expect(placeholders).toHaveLength(3);
  placeholders.forEach((placeholder) => {
    expect(getComputedStyle(placeholder).textAlign).toBe("center");
  });
});

it("retries when the full question list fails", async () => {
  mockQuestions
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce([]);
  renderQuestions();
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Unable to load questions.",
  );
  fireEvent.click(screen.getByRole("button", { name: "Retry" }));
  expect(
    await screen.findByText("No questions in this dataset."),
  ).toBeVisible();
});

it("reveals the full expected answer on hover", async () => {
  const answer =
    "A detailed expected answer that is longer than the visible cell.";
  mockQuestions.mockResolvedValueOnce([
    {
      id: "question",
      inputs: { question: "Question" },
      outputs: { expected_answer: answer },
    },
  ]);
  renderQuestions();
  fireEvent.mouseOver(await screen.findByText(answer));
  expect(await screen.findByRole("tooltip")).toHaveTextContent(answer);
});

it("shows a spinner in the download button until the CSV is ready", async () => {
  mockQuestions.mockResolvedValueOnce([
    { id: "question", inputs: { question: "Question" } },
  ]);
  let finishDownload!: (questions: unknown[]) => void;
  mockQuestions.mockImplementationOnce(
    () =>
      new Promise((resolve) => {
        finishDownload = resolve;
      }),
  );
  URL.createObjectURL = jest.fn(() => "blob:questions");
  URL.revokeObjectURL = jest.fn();
  const click = jest
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => undefined);
  try {
    renderQuestions();
    await screen.findByText("Question");
    const button = await screen.findByRole("button", {
      name: "Download questions",
    });
    fireEvent.click(button);
    expect(button).toHaveAttribute("aria-disabled", "true");
    expect(
      screen.getByRole("progressbar", {
        name: "Preparing dataset download...",
      }),
    ).toBeInTheDocument();
    await act(async () => finishDownload([]));
    await waitFor(() => expect(click).toHaveBeenCalledTimes(1));
    expect(button).toHaveAttribute("aria-disabled", "false");
  } finally {
    click.mockRestore();
  }
});

// BTGAI-3911: the Questions tab is titled the same way as the Experiments tab.
it("titles the table with a level-4 heading that counts every question", async () => {
  mockQuestions.mockImplementation(
    async ({ params }: { params: { offset: number } }) =>
      params.offset === 0
        ? Array.from({ length: 100 }, (_, index) => ({
            id: String(index),
            inputs: { question: `Question ${index}` },
          }))
        : [{ id: "last", inputs: { question: "Unique last question" } }],
  );
  renderQuestions();

  // 100 on the first page plus one on the second.
  expect(
    await screen.findByRole("heading", { level: 4, name: "Questions (101)" }),
  ).toBeInTheDocument();
});

it("shows the heading without a count until the questions have loaded", async () => {
  mockQuestions.mockReturnValue(new Promise(() => {}));
  renderQuestions();

  expect(
    screen.getByRole("heading", { level: 4, name: "Questions" }),
  ).toBeInTheDocument();
  expect(screen.queryByText(/Questions \(/)).toBeNull();
});
