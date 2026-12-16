import { getSigninConnectUrl } from "./signin-callback-url";

describe("getSigninConnectUrl", () => {
  it("sends the browser through the connect route back to the page", () => {
    const url = new URL(
      getSigninConnectUrl("/datasets?tab=mine"),
      "http://studio.test",
    );

    expect(url.pathname).toBe("/api/okta-one/connect");
    expect(url.searchParams.get("return_to")).toBe("/datasets?tab=mine");
    expect(url.searchParams.get("from")).toBe("signin");
  });
});
