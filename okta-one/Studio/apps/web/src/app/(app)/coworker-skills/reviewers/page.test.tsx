import ReviewersPage from "./page";
import { redirect } from "next/navigation";

jest.mock("next/navigation", () => ({ redirect: jest.fn() }));

describe("ReviewersPage", () => {
  it("redirects to the default reviewer tab", () => {
    ReviewersPage();

    expect(jest.mocked(redirect)).toHaveBeenCalledWith(
      "/coworker-skills/reviewers/mine",
    );
  });
});
