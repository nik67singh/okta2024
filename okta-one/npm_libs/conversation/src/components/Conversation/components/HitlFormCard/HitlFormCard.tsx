"use client";

import { FC, useCallback, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { Stack } from "@mui/material";
import { Box, Form } from "@okta/odyssey-react-mui";
import { styles } from "./HitlFormCard.styles";
import {
  FieldValue,
  FieldFormValues,
  HitlFormField as HitlFormFieldComponent,
  initialFieldValue,
} from "./fields";
import { HitlActionBar, HitlActionButtonConfig } from "./HitlActionBar";
import {
  formFieldValueToText,
  formValuesToText,
} from "../../../../lib/hitlForm";
import {
  actionKind,
  isDisplayOnlyField,
  isInputForm,
  isReviewForm,
  hitlCardCaption,
} from "./HitlFormCard.utils";
import { MarkdownRenderer } from "../Response/MarkdownRenderer";
import type {
  HitlForm,
  HitlFormAction,
  HitlFormField,
} from "../../../../types";

/** Fields a user can actually type into — excludes info_banner (display-only)
 * and any field the backend explicitly marked readonly. */
function editableFields(form: HitlForm): HitlFormField[] {
  return (
    form?.fields?.filter(
      (field) => !field.readonly && !isDisplayOnlyField(field),
    ) ?? []
  );
}

function defaultValuesFor(form: HitlForm): FieldFormValues {
  return Object.fromEntries(
    form.fields.map((f) => [f.id, initialFieldValue(f)]),
  );
}

function formActions(form: HitlForm): HitlFormAction[] {
  return form.actions ?? form.form_actions ?? [];
}

function formValueToPayloadString(
  value: FieldValue | HitlFormField["value"] | undefined,
): string {
  if (value == null) return "";
  if (Array.isArray(value)) return value.map(String).join(",");
  if (typeof value === "boolean") return String(value);
  return value;
}

export namespace HitlFormCard {
  export interface Props {
    /** Identifies this specific pause — a new id resets submitted/edit state,
     * matching the live-chat case where the same card instance gets reused
     * for the thread's next HITL pause. */
    actionId: string;
    form: HitlForm;
    hitlType?: string;
    disabled?: boolean;
    /** Plain decision string (e.g. "submit") or free-text comment — rides the
     * resume channel as a plain chat message, unchanged from today. */
    onDecision: (decision: string, displayText?: string) => void;
    /** Structured answers — sent as `form_values` alongside a readable
     * `message` for the conversation transcript. */
    onSubmitForm: (
      values: Record<string, string>,
      displayText: string,
      actionValue?: string,
    ) => void;
  }
}

export const HitlFormCard: FC<HitlFormCard.Props> = ({
  actionId,
  form,
  hitlType,
  disabled,
  onDecision,
  onSubmitForm,
}) => {
  const [submittedActionId, setSubmittedActionId] = useState<string | null>(
    null,
  );
  const { control, handleSubmit, reset } = useForm<FieldFormValues>({
    defaultValues: defaultValuesFor(form),
  });

  // Same card instance reused for the thread's next pause (a new actionId
  // without a remount) — adjust local mode and RHF form state to match the
  // new form during render (React's documented pattern for resetting state
  // on a prop change without an effect: https://react.dev/learn/you-might-not-need-an-effect#adjusting-some-state-when-a-prop-changes).
  const [prevActionId, setPrevActionId] = useState(actionId);
  if (actionId !== prevActionId) {
    setPrevActionId(actionId);
    reset(defaultValuesFor(form));
  }

  const isSubmitted = submittedActionId === actionId;
  const isDisabled = disabled || isSubmitted;
  const isReviewCard = isReviewForm({ form, type: hitlType ?? "" });
  const isInputCard = isInputForm({ form, type: hitlType ?? "" });

  const fieldsToEdit = useMemo(() => editableFields(form), [form]);
  const isEditableFormType = isInputCard;
  // A historical/non-live card always renders as a static view. Otherwise the
  // form type (input vs review) decides whether it is editable.
  const effectiveMode = isDisabled || !isEditableFormType ? "view" : "edit";

  const submitFormData = useCallback(
    (data: FieldFormValues, actionValue?: string, actionLabel?: string) => {
      const submissionValues: Record<string, string> = {};
      const summaryValues: Record<string, string> = {};
      const editableFieldIds = new Set(fieldsToEdit.map((f) => f.id));

      (form?.fields ?? [])
        .filter((field) => !isDisplayOnlyField(field))
        .forEach((field) => {
          const rawValue = editableFieldIds.has(field.id)
            ? data[field.id]
            : field.value;
          const parsedValue = formValueToPayloadString(rawValue);
          submissionValues[field.id] = parsedValue;
          summaryValues[field.id] = formFieldValueToText(field, parsedValue);
        });

      const summaryText = formValuesToText(form, summaryValues);
      const actionText = actionLabel?.trim() || actionValue?.trim();
      const displayText = actionText
        ? `${actionText}\n\n${summaryText}`
        : summaryText;
      setSubmittedActionId(actionId);
      onSubmitForm(submissionValues, displayText, actionValue);
    },
    [fieldsToEdit, form, actionId, setSubmittedActionId, onSubmitForm],
  );

  const submitEditedForm = useCallback(
    (actionValue?: string, actionLabel?: string) =>
      handleSubmit((data) => {
        submitFormData(data, actionValue, actionLabel);
      }),
    [handleSubmit, submitFormData],
  );

  const buttons: HitlActionButtonConfig[] = [];
  const actions = [...formActions(form)].sort((left, right) => {
    const leftKind = actionKind(left);
    const rightKind = actionKind(right);
    const actionOrder = (kind: string) =>
      kind === "cancel" ? 0 : kind === "submit" ? 2 : 1;
    return actionOrder(leftKind) - actionOrder(rightKind);
  });

  // Set caption based on form type
  const captionText = hitlCardCaption(form);

  // Helper to create a decision handler
  const handleDecision = useCallback(
    (decisionValue: string, label: string) => () => {
      setSubmittedActionId(actionId);
      onDecision(decisionValue, label);
    },
    [actionId, setSubmittedActionId, onDecision],
  );

  // Build buttons based on form state and action kinds
  actions.forEach((action, index) => {
    const kind = actionKind(action);
    const key = action.id ?? `${action.label}-${index}`;
    const isCancelAction = kind === "cancel";
    const variant = isCancelAction
      ? "floating"
      : kind === "submit"
        ? "primary"
        : action.variant;
    const actionValue =
      action.action?.trim() ||
      action.label?.trim() ||
      action.value?.trim() ||
      kind;
    const actionLabel = action.label?.trim() || actionValue;

    if (isEditableFormType) {
      // Input form: non-cancel actions submit form values; cancel-like actions
      // resume with a plain decision.
      buttons.push({
        key,
        label: actionLabel,
        variant,
        onClick: isCancelAction
          ? handleDecision(actionValue, actionLabel)
          : submitEditedForm(actionValue, actionLabel),
      });
    } else {
      // Review form: backend-provided actions map directly to decisions.
      buttons.push({
        key,
        label: actionLabel,
        variant,
        onClick: handleDecision(actionValue, actionLabel),
      });
    }
  });

  const formContent = (
    <Form
      formActions={
        buttons.length > 0 ? (
          <HitlActionBar
            buttons={buttons}
            captionText={captionText}
            disabled={isDisabled}
          />
        ) : undefined
      }
      isFullWidth
      name={form.title}
      title={form.title}
    >
      <>
        {!isReviewCard && form.description ? (
          <Box sx={styles.description}>
            <MarkdownRenderer>{form.description}</MarkdownRenderer>
          </Box>
        ) : null}
        <Stack spacing={2}>
          {form.fields.map((field) => (
            <HitlFormFieldComponent
              key={field.id}
              field={field}
              mode={effectiveMode}
              control={control}
              disabled={isDisabled}
            />
          ))}
        </Stack>
      </>
    </Form>
  );

  if (isReviewCard) {
    return (
      <Box sx={styles.approvalRoot}>
        <Box sx={styles.approvalInnerCard}>{formContent}</Box>
      </Box>
    );
  }

  return (
    <Box sx={styles.root}>
      <Box sx={styles.panel}>{formContent}</Box>
    </Box>
  );
};
