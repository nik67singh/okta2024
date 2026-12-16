import { Suspense } from "react";
import { act, render, waitFor } from "@testing-library/react";
import { redirect } from "next/navigation";
import DatasetPage from "./page";

jest.mock("next/navigation", () => ({
  redirect: jest.fn(),
}));

it("redirects to the experiments tab with the original query", async () => {
  await act(async () => {
    render(
      <Suspense fallback={null}>
        <DatasetPage
          params={Promise.resolve({ datasetId: "data 1" })}
          searchParams={Promise.resolve({ tag: ["one", "two"], search: "A B" })}
        />
      </Suspense>,
    );
  });

  await waitFor(() =>
    expect(redirect).toHaveBeenCalledWith(
      "/datasets/data%201/experiments?tag=one&tag=two&search=A+B",
    ),
  );
});
