import { odysseyTranslate } from "@okta/odyssey-react-mui";

const translate = odysseyTranslate as (
  key: string,
  values?: Record<string, string>,
) => string;

export const connectionsTranslationKeys = {
  connect: {
    action: "studio.connections.connect.action",
    ariaLabel: "studio.connections.connect.ariaLabel",
    startFailed: "studio.connections.connect.startFailed",
  },
  webLogin: {
    action: "studio.connections.webLogin.action",
    ariaLabel: "studio.connections.webLogin.ariaLabel",
    hint: "studio.connections.webLogin.hint",
  },
  connected: "studio.connections.connected",
} as const;

export const connectionsTranslations = {
  connect: {
    action: () => translate(connectionsTranslationKeys.connect.action),
    ariaLabel: () => translate(connectionsTranslationKeys.connect.ariaLabel),
    startFailed: () =>
      translate(connectionsTranslationKeys.connect.startFailed),
  },
  webLogin: {
    action: () => translate(connectionsTranslationKeys.webLogin.action),
    ariaLabel: () => translate(connectionsTranslationKeys.webLogin.ariaLabel),
    hint: () => translate(connectionsTranslationKeys.webLogin.hint),
  },
  connected: () => translate(connectionsTranslationKeys.connected),
} as const;
