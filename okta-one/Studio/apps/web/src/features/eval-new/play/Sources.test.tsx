import { getDisplaySources } from "../../../../../../../npm_libs/conversation/src/components/Sources/Sources";

it("keeps safe source URLs available for links", () => {
  const [source] = getDisplaySources([
    { title: "Benefits policy", uri: "https://example.com/policy" },
  ]);

  expect(source).toMatchObject({
    label: "Benefits policy",
    safeUrl: "https://example.com/policy",
  });
});

it("keeps internal source labels without making their URLs clickable", () => {
  const [source] = getDisplaySources([
    { title: "Internal handbook", uri: "s3://bucket/handbook" },
  ]);

  expect(source).toMatchObject({
    label: "Internal handbook",
    safeUrl: null,
  });
});
