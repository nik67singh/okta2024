import { redirect } from "next/navigation";
import EditCoworkerSkillRedirectPage from "./page";

jest.mock("next/navigation", () => ({ redirect: jest.fn() }));

it.each([
  { query: {}, url: "/coworker-skills/agent-id/edit" },
  {
    query: {
      step: "set-utterances",
      source: ["list", "shared"],
      empty: "",
      omitted: undefined,
    },
    url: "/coworker-skills/agent-id/edit?step=set-utterances&source=list&source=shared&empty=",
  },
])(
  "redirects the old URL while preserving query parameters: $url",
  async ({ query, url }) => {
    await EditCoworkerSkillRedirectPage({
      params: Promise.resolve({ skill_id: "agent-id" }),
      searchParams: Promise.resolve(query),
    });
    expect(redirect).toHaveBeenLastCalledWith(url);
  },
);
