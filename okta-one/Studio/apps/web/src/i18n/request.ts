import { getRequestConfig } from "next-intl/server";

import { DEFAULT_LOCALE, nextIntlMessages } from "@/locales";

export default getRequestConfig(async () => ({
  locale: DEFAULT_LOCALE,
  messages: nextIntlMessages,
}));
