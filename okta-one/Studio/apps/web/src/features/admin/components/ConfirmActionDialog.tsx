"use client";

import { Button, Dialog, Paragraph } from "@okta/odyssey-react-mui";
import { DismissibleCallout } from "@/components/common/feedback";
import { adminTranslations as t } from "../translations";

type ConfirmActionDialogProps = {
  body: string;
  confirmLabel: string;
  errorText?: string;
  isDestructive?: boolean;
  isOpen: boolean;
  isPending: boolean;
  onCancel: () => void;
  onConfirm: () => void;
  title: string;
};

/**
 * One confirmation step for every privileged action, so the consequence is always stated
 * before it happens and a failure shows up where the user is looking.
 */
export function ConfirmActionDialog({
  body,
  confirmLabel,
  errorText,
  isDestructive = false,
  isOpen,
  isPending,
  onCancel,
  onConfirm,
  title,
}: ConfirmActionDialogProps) {
  return (
    <Dialog
      isOpen={isOpen}
      onClose={() => {
        if (!isPending) onCancel();
      }}
      title={title}
      primaryCallToActionComponent={
        <Button
          isDisabled={isPending}
          label={isPending ? t.common.working() : confirmLabel}
          onClick={onConfirm}
          variant={isDestructive ? "danger" : "primary"}
        />
      }
      secondaryCallToActionComponent={
        <Button
          isDisabled={isPending}
          label={t.common.cancel()}
          onClick={onCancel}
          variant="secondary"
        />
      }
    >
      <Paragraph>{body}</Paragraph>
      {errorText ? (
        <DismissibleCallout
          role="alert"
          severity="error"
          text={errorText}
        />
      ) : null}
    </Dialog>
  );
}
