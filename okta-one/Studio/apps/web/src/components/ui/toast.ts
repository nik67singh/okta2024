import { toast as sonnerToast, type ExternalToast } from "sonner";

import {
  INFORMATIONAL_TOAST_AUTO_DISMISS_MS,
  SUCCESS_TOAST_AUTO_DISMISS_MS,
} from "@/components/common/feedback/timings";

function hasAction(options?: ExternalToast) {
  return Boolean(options?.action || options?.cancel || options?.closeButton);
}

function timedOptions(options: ExternalToast | undefined, duration: number) {
  return {
    ...options,
    duration: hasAction(options) ? Infinity : duration,
  } satisfies ExternalToast;
}

function persistentOptions(options?: ExternalToast) {
  return {
    ...options,
    closeButton: options?.closeButton ?? true,
    duration: Infinity,
  } satisfies ExternalToast;
}

const policyToast = ((
  message: Parameters<typeof sonnerToast>[0],
  options?: ExternalToast,
) =>
  sonnerToast(
    message,
    timedOptions(options, INFORMATIONAL_TOAST_AUTO_DISMISS_MS),
  )) as typeof sonnerToast;

Object.assign(policyToast, sonnerToast, {
  custom: (
    content: Parameters<typeof sonnerToast.custom>[0],
    options?: ExternalToast,
  ) =>
    sonnerToast.custom(
      content,
      timedOptions(options, INFORMATIONAL_TOAST_AUTO_DISMISS_MS),
    ),
  error: (
    message: Parameters<typeof sonnerToast.error>[0],
    options?: ExternalToast,
  ) => sonnerToast.error(message, persistentOptions(options)),
  info: (
    message: Parameters<typeof sonnerToast.info>[0],
    options?: ExternalToast,
  ) =>
    sonnerToast.info(
      message,
      timedOptions(options, INFORMATIONAL_TOAST_AUTO_DISMISS_MS),
    ),
  message: (
    message: Parameters<typeof sonnerToast.message>[0],
    options?: ExternalToast,
  ) =>
    sonnerToast.message(
      message,
      timedOptions(options, INFORMATIONAL_TOAST_AUTO_DISMISS_MS),
    ),
  success: (
    message: Parameters<typeof sonnerToast.success>[0],
    options?: ExternalToast,
  ) =>
    sonnerToast.success(
      message,
      timedOptions(options, SUCCESS_TOAST_AUTO_DISMISS_MS),
    ),
  warning: (
    message: Parameters<typeof sonnerToast.warning>[0],
    options?: ExternalToast,
  ) => sonnerToast.warning(message, persistentOptions(options)),
});

export { policyToast as toast };
