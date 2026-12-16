import { translate } from "../src/locales/translator";
export const storyText = (
  key:
    | "open"
    | "close"
    | "title"
    | "description"
    | "loading"
    | "retry"
    | "save"
    | "message"
    | "error"
    | "dismiss"
    | "selected"
    | "uploaded",
) => translate(`studio.storybook.coverage.${key}`);
