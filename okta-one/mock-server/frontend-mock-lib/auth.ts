import { MeResponse } from './types';

/** Fake `/api/v1/auth/me` response for standalone mock mode — no real Okta
 * login happens, so the dashboard layout needs a stand-in authenticated user. */
export function mockGetMe(): MeResponse {
  return {
    authenticated: true,
    user: {
      sub: "mock-user-00u1",
      email: "mock.user@okta.example",
      name: "Mock User",
      department: "Engineering",
      location: "Remote",
      worker_type: "employee",
    },
    connectors: {
      google: { connected: false },
      jira: { connected: false },
      servicenow: { connected: false },
      workday: { connected: false },
    },
    token_ref_id: "mock-ref-id",
    interaction_uris: {},
  };
}
