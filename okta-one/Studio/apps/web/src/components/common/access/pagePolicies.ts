import type { PolicyKey } from "@/lib/capabilities";
import type { StudioAccessPage } from "./translations";

// Which studio_rbac_policy row decides whether a page renders (BTGAI-3773).
// Read-level policies only: write actions inside a page (create, edit, run,
// upload) stay gated by their own policy where they are rendered, so a user
// who can read but not write still sees the page.
//
// The "admin" page (Super Admin console, BTGAI-3999) is the one exception: it follows the
// Super Admin role, not a policy row, because no deploy tier can open it to anyone else.
export const PAGE_POLICY: Record<
  Exclude<StudioAccessPage, "admin">,
  PolicyKey
> = {
  dashboard: "dashboard:read",
  expertAgents: "skill:read",
  tools: "tools:read",
  data: "data:read",
  coworkers: "coworkers:read",
  play: "chat:use",
  datasets: "eval_run:read",
  observability: "feedback:read",
};
