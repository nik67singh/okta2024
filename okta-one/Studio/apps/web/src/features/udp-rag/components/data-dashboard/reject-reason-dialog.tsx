"use client";

import { useEffect, useState, type ChangeEvent } from "react";
import { Button, Dialog, Paragraph, TextField } from "@okta/odyssey-react-mui";

import { ragDashboardTranslations } from "./translations";

export function RejectReasonDialog({
  isOpen,
  isSubmitting,
  onClose,
  onSubmit,
}: {
  isOpen: boolean;
  isSubmitting: boolean;
  onClose: () => void;
  onSubmit: (reason: string) => void;
}) {
  const [reason, setReason] = useState("");

  useEffect(() => {
    if (isOpen) setReason("");
  }, [isOpen]);

  const trimmedReason = reason.trim();

  return (
    <Dialog
      isOpen={isOpen}
      onClose={() => {
        if (!isSubmitting) onClose();
      }}
      primaryCallToActionComponent={
        <Button
          isDisabled={!trimmedReason || isSubmitting}
          label={ragDashboardTranslations.dialog.rejectSubmit()}
          onClick={() => onSubmit(trimmedReason)}
          variant="danger"
        />
      }
      secondaryCallToActionComponent={
        <Button
          isDisabled={isSubmitting}
          label={ragDashboardTranslations.dialog.rejectCancel()}
          onClick={onClose}
          variant="secondary"
        />
      }
      title={ragDashboardTranslations.dialog.rejectTitle()}
    >
      <Paragraph>
        {ragDashboardTranslations.dialog.rejectDescription()}
      </Paragraph>
      <TextField
        isDisabled={isSubmitting}
        isMultiline
        label={ragDashboardTranslations.dialog.rejectReasonLabel()}
        onChange={(event: ChangeEvent<HTMLTextAreaElement>) =>
          setReason(event.target.value)
        }
        placeholder={ragDashboardTranslations.dialog.rejectReasonPlaceholder()}
        value={reason}
      />
    </Dialog>
  );
}
