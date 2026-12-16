import { translate } from "@/locales/translator";

export const collectionsTranslations = {
  errors: {
    loadFailed: () => translate("studio.collections.errors.loadFailed"),
  },
} as const;
