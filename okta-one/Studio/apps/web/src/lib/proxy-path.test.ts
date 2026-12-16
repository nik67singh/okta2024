import { safeJoinProxyPath } from "./proxy-path";

describe("safeJoinProxyPath", () => {
  it("joins ordinary segments", () => {
    expect(safeJoinProxyPath(["threads", "123", "history"])).toBe(
      "threads/123/history",
    );
  });

  it("rejects a literal .. segment", () => {
    // BTGAI-2751 / BTVULN-935: Next.js decodes %2E%2E to ".." before this
    // runs, so the reported PoC (GET /api/fastapi/langgraph/%2E%2E%2Fskills)
    // arrives here as the segment "..".
    expect(safeJoinProxyPath([".."])).toBeNull();
    expect(safeJoinProxyPath(["..", "skills"])).toBeNull();
    expect(safeJoinProxyPath(["threads", "..", "skills"])).toBeNull();
  });

  it("rejects a literal . segment", () => {
    expect(safeJoinProxyPath(["."])).toBeNull();
    expect(safeJoinProxyPath(["threads", "."])).toBeNull();
  });

  it("rejects a double-encoded traversal segment", () => {
    // %252E%252E decodes once (by Next.js's router) to "%2E%2E", then again
    // (here) to "..". Defends against a router that stops decoding, or an
    // attacker who double-encodes to slip past a check that only decodes once.
    expect(safeJoinProxyPath(["%2E%2E"])).toBeNull();
    expect(safeJoinProxyPath(["%2e%2e"])).toBeNull();
  });

  it("rejects a segment containing a slash or backslash", () => {
    // A segment shouldn't be able to contain its own separator — that would
    // mean smuggling an extra path boundary the router never parsed as one.
    expect(safeJoinProxyPath(["foo/bar"])).toBeNull();
    expect(safeJoinProxyPath(["foo\\bar"])).toBeNull();
    expect(safeJoinProxyPath(["%2F"])).toBeNull();
  });

  it("rejects an empty segment", () => {
    expect(safeJoinProxyPath([""])).toBeNull();
    expect(safeJoinProxyPath(["threads", ""])).toBeNull();
  });

  it("rejects a malformed percent-escape rather than throwing", () => {
    expect(safeJoinProxyPath(["%"])).toBeNull();
    expect(safeJoinProxyPath(["%zz"])).toBeNull();
  });

  it("allows segments that merely contain dots without being exactly . or ..", () => {
    expect(safeJoinProxyPath(["file.json"])).toBe("file.json");
    expect(safeJoinProxyPath(["v1.2.3"])).toBe("v1.2.3");
  });

  it("encodes a segment containing a query-string separator", () => {
    // A raw "?" in the joined path would otherwise be reinterpreted by the
    // URL parser as the start of a query string once concatenated into the
    // upstream URL — truncating the intended path and letting the caller
    // inject query params on the outbound request.
    const result = safeJoinProxyPath(["skills", "foo?bar=1"]);
    expect(result).toBe("skills/foo%3Fbar%3D1");
    const url = new URL(`https://fastapi.example.test/api/x/${result}`);
    expect(url.pathname).toBe("/api/x/skills/foo%3Fbar%3D1");
    expect(url.search).toBe("");
  });

  it("encodes a segment containing a fragment separator", () => {
    const result = safeJoinProxyPath(["skills", "foo#bar"]);
    expect(result).toBe("skills/foo%23bar");
    const url = new URL(`https://fastapi.example.test/api/x/${result}`);
    expect(url.pathname).toBe("/api/x/skills/foo%23bar");
    expect(url.hash).toBe("");
  });

  it("encodes a segment containing a space", () => {
    expect(safeJoinProxyPath(["foo bar"])).toBe("foo%20bar");
  });

  it("does not double-encode an already-percent-encoded segment", () => {
    // Next.js's router decodes the raw URL once before this function ever
    // sees a segment, so "%40user" arriving here means the caller's raw URL
    // literally contained "%2540user" — decoding once (this function) then
    // encoding once (for the new outbound request) produces the correct
    // single-encoded form for that hop, not a second pass over one encoding.
    expect(safeJoinProxyPath(["%40user"])).toBe("%40user");
  });
});
