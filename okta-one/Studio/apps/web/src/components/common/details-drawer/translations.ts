import { translate } from "@/locales/translator";

export const detailsDrawerTranslations = {
  actions: {
    close: () => translate("studio.detailsDrawer.actions.close"),
  },
  empty: {
    description: () => translate("studio.detailsDrawer.empty.description"),
    title: () => translate("studio.detailsDrawer.empty.title"),
  },
  error: {
    defaultText: () => translate("studio.detailsDrawer.error.defaultText"),
    title: () => translate("studio.detailsDrawer.error.title"),
  },
  loading: {
    details: () => translate("studio.detailsDrawer.loading.details"),
  },
} as const;
