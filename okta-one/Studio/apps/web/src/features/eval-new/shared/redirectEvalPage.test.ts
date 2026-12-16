import { redirect } from "next/navigation";
import { GET } from "@/app/(app)/eval-new/[[...path]]/route";
import type { EvalPageSearchParams } from "./redirectEvalPage";

jest.mock("next/navigation", () => ({
  redirect: jest.fn((url: string) => {
    throw new Error(`REDIRECT:${url}`);
  }),
  notFound: jest.fn(() => {
    throw new Error("NOT_FOUND");
  }),
}));

beforeEach(() => jest.clearAllMocks());
afterEach(() => jest.restoreAllMocks());

function visit(path: string[], query: EvalPageSearchParams = {}) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    for (const item of Array.isArray(value)
      ? value
      : value === undefined
        ? []
        : [value])
      search.append(key, item);
  }
  return GET(
    { url: `http://localhost/eval-new/${path.join("/")}?${search}` } as Request,
    {
      params: Promise.resolve({ path }),
    },
  );
}

it.each([
  [[], {}, "/play"],
  [
    [],
    { tab: "dataset-experiments", search: "Support" },
    "/datasets?search=Support",
  ],
  [[], { tab: "unknown" }, "/play"],
  [
    ["play"],
    { threadId: "chat 1", tag: ["a", "b"] },
    "/play?threadId=chat+1&tag=a&tag=b",
  ],
  [["dataset-experiments"], { search: "Support" }, "/datasets?search=Support"],
  [
    ["dataset-experiments", "data 1"],
    { page: "2" },
    "/datasets/data%201/experiments?page=2",
  ],
  [
    ["dataset-experiments", "data", "experiments"],
    {},
    "/datasets/data/experiments",
  ],
  [
    ["dataset-experiments", "data", "questions"],
    { search: "test", tag: ["a", "b"] },
    "/datasets/data/questions?search=test&tag=a&tag=b",
  ],
  [
    ["experiments", "new"],
    { datasetId: "data" },
    "/datasets/experiments/new?datasetId=data",
  ],
  [
    ["experiments", "eval 1"],
    { datasetId: "data" },
    "/datasets/experiments/runs/eval%201?datasetId=data",
  ],
  [
    ["experiments", "sessions", "session 1"],
    { datasetId: "data", name: "Run 1" },
    "/datasets/data/experiments/session%201?name=Run+1",
  ],
  [
    ["experiments", "sessions", "session"],
    {},
    "/datasets/experiments/sessions/session",
  ],
  [
    ["experiments", "sessions", "session"],
    { datasetId: "" },
    "/datasets/experiments/sessions/session",
  ],
] satisfies [string[], EvalPageSearchParams, string][])(
  "redirects %j preserving its supported parameters",
  async (path, query, expected) => {
    await expect(visit(path, query)).rejects.toThrow(`REDIRECT:${expected}`);
    expect(redirect).toHaveBeenCalledWith(expected);
  },
);

it("handles an omitted optional catch-all parameter", async () => {
  await expect(
    GET({ url: "http://localhost/eval-new" } as Request, {
      params: Promise.resolve({}),
    }),
  ).rejects.toThrow("REDIRECT:/play");
});

it.each([
  ["unknown"],
  ["play", "extra"],
  ["dataset-experiments", "data", "invalid"],
  ["dataset-experiments", "data", "questions", "extra"],
  ["experiments"],
  ["experiments", "new", "extra"],
  ["experiments", "sessions", "id", "extra"],
  ["template-preview", "unknown"],
  ["template-preview", "experiment", "unknown"],
  ["template-preview", "experiment", "question-results", "extra"],
])("rejects unsupported legacy path %j", async (...path) => {
  jest.replaceProperty(process, "env", {
    ...process.env,
    NODE_ENV: "development",
  });
  await expect(visit(path)).rejects.toThrow("NOT_FOUND");
  expect(redirect).not.toHaveBeenCalled();
});

it.each([undefined, "eval-diagnostics", "question-results"])(
  "preserves development preview %s",
  async (tab) => {
    jest.replaceProperty(process, "env", {
      ...process.env,
      NODE_ENV: "development",
    });
    const path = ["template-preview", "experiment", ...(tab ? [tab] : [])];
    await expect(visit(path, { name: "Preview 1" })).rejects.toThrow(
      `REDIRECT:/datasets/template-preview/experiment/${tab ?? "eval-diagnostics"}?name=Preview+1`,
    );
  },
);

it.each(["production", "test"] as const)(
  "hides previews in %s",
  async (environment) => {
    jest.replaceProperty(process, "env", {
      ...process.env,
      NODE_ENV: environment,
    });
    await expect(visit(["template-preview", "experiment"])).rejects.toThrow(
      "NOT_FOUND",
    );
    expect(redirect).not.toHaveBeenCalled();
  },
);
