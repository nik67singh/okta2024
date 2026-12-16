import PreviewPage from "./page";

jest.mock("next/navigation", () => ({
  notFound: () => {
    throw new Error("NOT_FOUND");
  },
  redirect: (url: string) => {
    throw new Error(`REDIRECT:${url}`);
  },
}));
jest.mock("@/features/eval-new/detail-preview/ExperimentDetailPreview", () => ({
  ExperimentDetailPreview: () => null,
}));
afterEach(() => jest.restoreAllMocks());

it("does not expose the preview outside development", async () => {
  jest.replaceProperty(process, "env", {
    ...process.env,
    NODE_ENV: "production",
  });
  await expect(
    PreviewPage({
      params: Promise.resolve({ tab: ["eval-diagnostics"] }),
      searchParams: Promise.resolve({}),
    }),
  ).rejects.toThrow("NOT_FOUND");
});
it("redirects the base URL preserving query parameters", async () => {
  jest.replaceProperty(process, "env", {
    ...process.env,
    NODE_ENV: "development",
  });
  await expect(
    PreviewPage({
      params: Promise.resolve({}),
      searchParams: Promise.resolve({ filter: ["one", "two"] }),
    }),
  ).rejects.toThrow(
    "REDIRECT:/datasets/template-preview/experiment/eval-diagnostics?filter=one&filter=two",
  );
});
it("rejects unknown tab paths", async () => {
  jest.replaceProperty(process, "env", {
    ...process.env,
    NODE_ENV: "development",
  });
  await expect(
    PreviewPage({
      params: Promise.resolve({ tab: ["missing"] }),
      searchParams: Promise.resolve({}),
    }),
  ).rejects.toThrow("NOT_FOUND");
});
