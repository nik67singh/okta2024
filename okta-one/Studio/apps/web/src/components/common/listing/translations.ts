import { translate } from "@/locales/translator";

export const listingTranslationKeys = {
  error: {
    defaultText: "studio.listing.error.defaultText",
    defaultTitle: "studio.listing.error.defaultTitle",
    retry: "studio.listing.error.retry",
  },
  empty: {
    defaultDescription: "studio.listing.empty.defaultDescription",
    defaultTitle: "studio.listing.empty.defaultTitle",
  },
  noResults: {
    defaultDescription: "studio.listing.noResults.defaultDescription",
    defaultTitle: "studio.listing.noResults.defaultTitle",
  },
  tabs: {
    ariaLabel: "studio.listing.tabs.ariaLabel",
  },
} as const;

export const listingTranslations = {
  error: {
    defaultText: () => translate(listingTranslationKeys.error.defaultText),
    defaultTitle: () => translate(listingTranslationKeys.error.defaultTitle),
    retry: () => translate(listingTranslationKeys.error.retry),
  },
  empty: {
    defaultDescription: () =>
      translate(listingTranslationKeys.empty.defaultDescription),
    defaultTitle: () => translate(listingTranslationKeys.empty.defaultTitle),
  },
  noResults: {
    defaultDescription: () =>
      translate(listingTranslationKeys.noResults.defaultDescription),
    defaultTitle: () =>
      translate(listingTranslationKeys.noResults.defaultTitle),
  },
  tabs: {
    ariaLabel: () => translate(listingTranslationKeys.tabs.ariaLabel),
  },
} as const;
