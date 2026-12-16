import type { ListingPageTemplateProps } from "./types";

type Props = ListingPageTemplateProps<{ id: string }>;
const base = {
  title: "Resources",
  tabs: [{ id: "play", label: "Play", content: null }],
};
const onTabChange = (_id: string) => undefined;

it("accepts exactly one tab selection mode", () => {
  const valid: Props[] = [
    base,
    { ...base, tabBasePath: "/resources" },
    { ...base, tabQueryParam: "tab" },
    { ...base, activeTabId: "play", onTabChange },
  ];
  expect(valid).toHaveLength(4);

  // @ts-expect-error Path and query selection cannot be combined.
  const pathAndQuery: Props = {
    ...base,
    tabBasePath: "/resources",
    tabQueryParam: "tab",
  };
  // @ts-expect-error Path selection owns the active tab and navigation.
  const pathAndControlled: Props = {
    ...base,
    tabBasePath: "/resources",
    activeTabId: "play",
    onTabChange,
  };
  // @ts-expect-error Query selection owns the active tab and navigation.
  const queryAndControlled: Props = {
    ...base,
    tabQueryParam: "tab",
    activeTabId: "play",
    onTabChange,
  };
  // @ts-expect-error Controlled selection requires a change handler.
  const missingHandler: Props = { ...base, activeTabId: "play" };
  // @ts-expect-error A change handler requires a controlled selection.
  const missingSelection: Props = { ...base, onTabChange };
  expect([
    pathAndQuery,
    pathAndControlled,
    queryAndControlled,
    missingHandler,
    missingSelection,
  ]).toHaveLength(5);
});
