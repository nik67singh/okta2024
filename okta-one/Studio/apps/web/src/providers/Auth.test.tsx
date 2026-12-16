import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { signIn as nextAuthSignIn } from "next-auth/react";

import { AuthProvider, useAuthContext } from "./Auth";

jest.mock("next-auth/react", () => ({
  useSession: () => ({ data: null, status: "unauthenticated" }),
  signIn: jest.fn(),
  signOut: jest.fn(),
}));

const mockSignIn = jest.mocked(nextAuthSignIn);

function wrapper({ children }: { children: ReactNode }) {
  return <AuthProvider>{children}</AuthProvider>;
}

it("runs the Okta One agent login after signing in, back on the current page", async () => {
  window.history.replaceState(null, "", "/play?tab=chat");
  const { result } = renderHook(() => useAuthContext(), { wrapper });

  await act(async () => {
    await result.current.signIn();
  });

  expect(mockSignIn).toHaveBeenCalledWith("okta", {
    callbackUrl:
      "/api/okta-one/connect?return_to=%2Fplay%3Ftab%3Dchat&from=signin",
  });
});
