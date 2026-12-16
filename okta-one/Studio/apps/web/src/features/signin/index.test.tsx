import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { signIn } from "next-auth/react";

import { useAuthContext } from "@/providers/Auth";
import SigninInterface from ".";

const push = jest.fn();
let returnTo: string | null = null;

jest.mock("next/navigation", () => ({
  useRouter: () => ({ push }),
  useSearchParams: () => new URLSearchParams(returnTo ? { returnTo } : {}),
}));
jest.mock("next-auth/react", () => ({ signIn: jest.fn() }));
jest.mock("@/providers/Auth", () => ({ useAuthContext: jest.fn() }));

const mockUseAuthContext = jest.mocked(useAuthContext);

describe("SigninInterface callback navigation", () => {
  beforeEach(() => {
    push.mockReset();
    returnTo = null;
    mockUseAuthContext.mockReturnValue({ isAuthenticated: true } as ReturnType<
      typeof useAuthContext
    >);
  });

  it.each(["https://evil.example", "//evil.example", "/\\evil.example"])(
    "rejects unsafe return URL %s",
    async (unsafeUrl) => {
      returnTo = unsafeUrl;
      render(<SigninInterface />);

      await waitFor(() => expect(push).toHaveBeenCalledWith("/"));
    },
  );

  it("preserves a root-relative return URL and its query string", async () => {
    returnTo = "/coworker-skills?owner=mine";
    render(<SigninInterface />);

    await waitFor(() =>
      expect(push).toHaveBeenCalledWith("/coworker-skills?owner=mine"),
    );
  });
});

describe("SigninInterface sign-in", () => {
  const mockSignIn = jest.mocked(signIn);

  beforeEach(() => {
    mockSignIn.mockReset();
    returnTo = null;
    mockUseAuthContext.mockReturnValue({
      isAuthenticated: false,
    } as ReturnType<typeof useAuthContext>);
  });

  it("runs the Okta One agent login after the Studio login, back to the requested page", () => {
    returnTo = "/datasets";
    render(<SigninInterface />);

    fireEvent.click(screen.getByRole("button", { name: "Continue with Okta" }));

    expect(mockSignIn).toHaveBeenCalledWith("okta", {
      callbackUrl: "/api/okta-one/connect?return_to=%2Fdatasets&from=signin",
    });
  });

  it("connects back to the root for an unsafe return URL", () => {
    returnTo = "//evil.example";
    render(<SigninInterface />);

    fireEvent.click(screen.getByRole("button", { name: "Continue with Okta" }));

    expect(mockSignIn).toHaveBeenCalledWith("okta", {
      callbackUrl: "/api/okta-one/connect?return_to=%2F&from=signin",
    });
  });
});
