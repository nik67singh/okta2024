import { http, HttpResponse } from "msw";
import { agents, dataset, policies, session } from "./fixtures";
import { featureHandlers } from "./feature-handlers";

export const handlers = {
  ...featureHandlers,
  auth: [http.get("/api/auth/session", () => HttpResponse.json(session))],
  access: [
    http.get("/api/rbac/access", () =>
      HttpResponse.json({
        email: session.user.email,
        isSuperAdmin: true,
        ownership: {},
        policies,
      }),
    ),
  ],
  agents: [http.get("/api/studio/skills", () => HttpResponse.json(agents))],
  datasets: [
    http.get("/api/studio/eval/datasets", () => HttpResponse.json([dataset])),
  ],
  status: [
    http.get("/api/studio/eval/status/:id", ({ params }) =>
      HttpResponse.json({
        eval_id: params.id,
        status: "running",
        total: 100,
        completed: 20,
        permissions: { canCancel: true, canRerun: true },
      }),
    ),
  ],
};
