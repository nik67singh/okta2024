import { notFound } from "next/navigation";

import { ManageReviewersPage } from "@/features/skills/components/skills-dashboard-new/ManageReviewersPage";

export default async function ReviewersTabPage({
  params,
}: {
  params: Promise<{ tab: string }>;
}) {
  const { tab } = await params;
  if (tab !== "mine" && tab !== "all") notFound();

  return <ManageReviewersPage />;
}
