import { translate } from "@/locales/translator";

// The Studio pages that render RequireStudioRole, each with its own
// no-role message (BTGAI-3773).
export type StudioAccessPage =
  | "dashboard"
  | "expertAgents"
  | "tools"
  | "data"
  | "coworkers"
  | "play"
  | "datasets"
  | "observability"
  | "admin";

type AccessPageCopy = {
  // The page's own title and subtitle, so the header reads the same as it
  // does for a user with access. Reuses each page's existing keys.
  pageTitle: () => string;
  pageDescription: () => string;
  // The message in the access-required card.
  title: () => string;
  description: () => string;
};

export const accessTranslations = {
  contactAction: () => translate("studio.access.contactAction"),
  required: {
    dashboard: {
      pageTitle: () => translate("studio.access.required.dashboard.pageTitle"),
      pageDescription: () =>
        translate("studio.access.required.dashboard.pageDescription"),
      title: () => translate("studio.access.required.dashboard.title"),
      description: () =>
        translate("studio.access.required.dashboard.description"),
    },
    expertAgents: {
      pageTitle: () => translate("studio.sidebar.nav.expertAgents"),
      pageDescription: () => translate("studio.expertAgents.page.description"),
      title: () => translate("studio.access.required.expertAgents.title"),
      description: () =>
        translate("studio.access.required.expertAgents.description"),
    },
    tools: {
      pageTitle: () => translate("studio.tools.page.title"),
      pageDescription: () => translate("studio.tools.page.description"),
      title: () => translate("studio.access.required.tools.title"),
      description: () => translate("studio.access.required.tools.description"),
    },
    data: {
      pageTitle: () => translate("studio.rag.page.title"),
      pageDescription: () => translate("studio.rag.page.description"),
      title: () => translate("studio.access.required.data.title"),
      description: () => translate("studio.access.required.data.description"),
    },
    coworkers: {
      pageTitle: () => translate("studio.access.required.coworkers.pageTitle"),
      pageDescription: () => translate("studio.digitalCoworkers.description"),
      title: () => translate("studio.access.required.coworkers.title"),
      description: () =>
        translate("studio.access.required.coworkers.description"),
    },
    play: {
      pageTitle: () => translate("studio.evalNew.play"),
      pageDescription: () => translate("studio.evalNew.description"),
      title: () => translate("studio.access.required.play.title"),
      description: () => translate("studio.access.required.play.description"),
    },
    datasets: {
      pageTitle: () => translate("studio.evalNew.datasets"),
      pageDescription: () => translate("studio.evalNew.description"),
      title: () => translate("studio.access.required.datasets.title"),
      description: () =>
        translate("studio.access.required.datasets.description"),
    },
    observability: {
      pageTitle: () => translate("studio.observability.title"),
      pageDescription: () => translate("studio.observability.description"),
      title: () => translate("studio.access.required.observability.title"),
      description: () =>
        translate("studio.access.required.observability.description"),
    },
    admin: {
      pageTitle: () => translate("studio.admin.page.title"),
      pageDescription: () => translate("studio.admin.page.description"),
      title: () => translate("studio.admin.denied.title"),
      description: () => translate("studio.admin.denied.text"),
    },
  } satisfies Record<StudioAccessPage, AccessPageCopy>,
  error: {
    retry: () => translate("studio.access.error.retry"),
    text: () => translate("studio.access.error.text"),
    title: () => translate("studio.access.error.title"),
  },
  loading: {
    label: () => translate("studio.access.loading.label"),
  },
} as const;
