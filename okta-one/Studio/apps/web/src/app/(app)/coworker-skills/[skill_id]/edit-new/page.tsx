import { redirect } from "next/navigation";

export default async function EditCoworkerSkillRedirectPage({
  params,
  searchParams,
}: {
  params: Promise<{ skill_id: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { skill_id } = await params;
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(await searchParams)) {
    for (const entry of Array.isArray(value) ? value : [value]) {
      if (entry !== undefined) query.append(key, entry);
    }
  }
  const serializedQuery = query.toString();
  const suffix = serializedQuery ? `?${serializedQuery}` : "";
  redirect(`/coworker-skills/${encodeURIComponent(skill_id)}/edit${suffix}`);
}
