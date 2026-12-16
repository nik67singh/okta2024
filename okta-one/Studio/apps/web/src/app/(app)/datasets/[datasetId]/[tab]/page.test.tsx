import { Suspense } from "react";
import { act, render, screen } from "@testing-library/react";
import { notFound } from "next/navigation";
import DatasetTabPage from "./page";

jest.mock("next/navigation", () => ({
  notFound: jest.fn(),
}));
jest.mock("@/features/eval-new/dataset-experiments/DatasetDetails", () => ({
  DatasetDetails: ({ datasetId, tab }: { datasetId: string; tab: string }) => (
    <div>{`${datasetId}:${tab}`}</div>
  ),
}));

beforeEach(() => jest.clearAllMocks());

it.each(["experiments", "questions"])("renders the %s tab", async (tab) => {
  await act(async () => {
    render(
      <Suspense fallback={null}>
        <DatasetTabPage
          params={Promise.resolve({ datasetId: "data 1", tab })}
        />
      </Suspense>,
    );
  });

  expect(await screen.findByText(`data 1:${tab}`)).toBeInTheDocument();
  expect(notFound).not.toHaveBeenCalled();
});

it("rejects an unknown tab", async () => {
  await act(async () => {
    render(
      <Suspense fallback={null}>
        <DatasetTabPage
          params={Promise.resolve({ datasetId: "data 1", tab: "missing" })}
        />
      </Suspense>,
    );
  });

  await screen.findByText("data 1:missing");
  expect(notFound).toHaveBeenCalledTimes(1);
});
