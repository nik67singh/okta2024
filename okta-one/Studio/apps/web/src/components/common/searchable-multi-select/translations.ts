import { translate } from "@/locales/translator";

export const searchableMultiSelectTranslations = {
  addCustom: (value: string) =>
    translate("studio.common.searchableMultiSelect.addCustom", { value }),
  clear: () => translate("studio.common.searchableMultiSelect.clear"),
  close: () => translate("studio.common.searchableMultiSelect.close"),
  noOptions: () => translate("studio.common.searchableMultiSelect.noOptions"),
  open: () => translate("studio.common.searchableMultiSelect.open"),
};
