import { render, screen } from "@testing-library/react";
import { useQueryClient } from "@tanstack/react-query";
import { ReactQueryProvider } from "./ReactQueryProvider";

function QueryClientProbe() {
  const queryClient = useQueryClient();
  return <span data-testid="query-client">{String(Boolean(queryClient))}</span>;
}

describe("ReactQueryProvider", () => {
  it("renders children with a shared React Query client", () => {
    render(
      <ReactQueryProvider>
        <QueryClientProbe />
      </ReactQueryProvider>,
    );

    expect(screen.getByTestId("query-client")).toHaveTextContent("true");
  });
});
