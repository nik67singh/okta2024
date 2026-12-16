import {
  getOktaOneConnectUrl,
  readConnectOutcome,
  stripConnectOutcome,
} from "./connect-url";

it("builds the Studio connect route with the return path and prompt", () => {
  const url = new URL(
    getOktaOneConnectUrl("/play?tab=chat", "login"),
    "http://studio.test",
  );

  expect(url.pathname).toBe("/api/okta-one/connect");
  expect(url.searchParams.get("return_to")).toBe("/play?tab=chat");
  expect(url.searchParams.get("prompt")).toBe("login");
});

it.each([
  ["?okta_one=connected", { kind: "connected" }],
  [
    "?okta_one=error&okta_one_reason=access_denied",
    { kind: "error", reason: "access_denied" },
  ],
  ["?okta_one=error", { kind: "error", reason: "" }],
  ["?okta_one=other", null],
  ["", null],
])("reads the outcome from %p", (search, expected) => {
  expect(readConnectOutcome(search)).toEqual(expected);
});

it("strips only the outcome parameters", () => {
  expect(
    stripConnectOutcome("?tab=chat&okta_one=error&okta_one_reason=x"),
  ).toBe("?tab=chat");
  expect(stripConnectOutcome("?okta_one=connected")).toBe("");
});
