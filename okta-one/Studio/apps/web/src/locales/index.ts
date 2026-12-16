import type { OdysseyProviderProps } from "@okta/odyssey-react-mui";
import en from "./en.json";

type TranslationBundle = Record<string, string>;
type OdysseyTranslationOverrides = NonNullable<
  OdysseyProviderProps<"en">["translationOverrides"]
>;

export type NestedMessages = {
  [key: string]: string | NestedMessages;
};

export const DEFAULT_LOCALE = "en";
export const flatEnglishMessages: TranslationBundle = en;

export const translationOverrides = {
  en,
} satisfies OdysseyTranslationOverrides;

function normalizeIcuPlaceholders(message: string) {
  return message.replace(/{{\s*([\w.-]+)\s*}}/g, "{$1}");
}

export function createNextIntlMessages(messages: TranslationBundle) {
  return Object.entries(messages).reduce<NestedMessages>(
    (nextMessages, [flatKey, message]) => {
      const path = flatKey.split(".");
      let cursor = nextMessages;

      path.forEach((part, index) => {
        if (index === path.length - 1) {
          cursor[part] = normalizeIcuPlaceholders(message);
          return;
        }

        const nextValue = cursor[part];
        if (!nextValue || typeof nextValue === "string") {
          cursor[part] = {};
        }

        cursor = cursor[part] as NestedMessages;
      });

      return nextMessages;
    },
    {},
  );
}

export const nextIntlMessages = createNextIntlMessages(flatEnglishMessages);
