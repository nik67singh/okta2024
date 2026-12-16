import { translate } from "@/locales/translator";

export const providerTranslations = {
  loading: {
    appLabel: () => translate("studio.app.loading.appLabel"),
    appText: () => translate("studio.app.loading.appText"),
  },
} as const;
