import React, {
  useCallback,
  useId,
  useMemo,
  type ChangeEvent,
  type FormEvent,
} from "react";
import type { SelectChangeEvent } from "@mui/material";
import {
  Box,
  CircularProgress,
  Form,
  HintLink,
  IconWithTooltip,
  Select,
  TextField,
  type TextFieldProps,
} from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { createExpertAgentNewTranslations as t } from "../translations";
import type {
  Category,
  ExpertAgentDraft,
  ProfileErrors,
  ProfileField,
} from "../types";
import { addExpertAgentProfileStepStyles as styles } from "./AddExpertAgentProfileStep.styles";
import { useExpertAgentNameAvailability } from "../../use-expert-agent-name-availability";

type AddExpertAgentProfileStepProps = {
  categories: readonly Category[];
  context: WorkflowStepContext<ExpertAgentDraft>;
  errors: ProfileErrors;
  onClearError: (field: ProfileField) => void;
  skillId?: string;
  isNameAndDescriptionReadOnly?: boolean;
};

export function AddExpertAgentProfileStep({
  categories,
  context,
  errors,
  onClearError,
  isNameAndDescriptionReadOnly = false,
  skillId,
}: AddExpertAgentProfileStepProps) {
  const nameStatusId = useId();
  const nameAvailability = useExpertAgentNameAvailability(
    context.data.skillName,
    skillId,
  );
  const categoryOptions = useMemo(
    () => [
      { text: t.options.selectCategory(), value: "" },
      ...categories.map((category) => ({
        text: category.display_name || category.category_name,
        value: category.category_id,
      })),
    ],
    [categories],
  );

  const handleDescriptionGuidanceClick = useCallback(
    (event: React.MouseEvent<HTMLAnchorElement>) => {
      event.preventDefault();
    },
    [],
  );

  const descriptionGuidanceTooltip = useMemo<
    TextFieldProps["HintLinkComponent"]
  >(
    () => (
      <HintLink
        href="#"
        onClick={handleDescriptionGuidanceClick}
        testId="expert-agent-description-guidance-link"
      >
        <IconWithTooltip
          placement="top"
          testId="expert-agent-description-guidance-tooltip"
          tooltipText={t.hints.descriptionGuidance()}
        />
      </HintLink>
    ),
    [handleDescriptionGuidanceClick],
  );

  const handleSubmit = useCallback((event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
  }, []);

  const handleSkillNameChange = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      if (isNameAndDescriptionReadOnly) return;
      onClearError("skillName");
      context.updateData({ skillName: event.target.value });
    },
    [context, isNameAndDescriptionReadOnly, onClearError],
  );

  const handleDescriptionChange = useCallback(
    (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      if (isNameAndDescriptionReadOnly) return;
      onClearError("description");
      context.updateData({ description: event.target.value });
    },
    [context, isNameAndDescriptionReadOnly, onClearError],
  );

  const handleCategoryChange = useCallback(
    (event: SelectChangeEvent<string | string[]>) => {
      const nextCategoryId = Array.isArray(event.target.value)
        ? (event.target.value[0] ?? "")
        : event.target.value;

      onClearError("categoryId");
      context.updateData({ categoryId: nextCategoryId });
    },
    [context, onClearError],
  );

  const handleSystemInstructionChange = useCallback(
    (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      onClearError("systemInstruction");
      context.updateData({ systemInstruction: event.target.value });
    },
    [context, onClearError],
  );

  return (
    <Box sx={styles.formLayout}>
      <Form
        isFullWidth
        name="expert-agent-profile"
        noValidate
        onSubmit={handleSubmit}
        testId="add-expert-agent-profile-step"
      >
        <Box sx={styles.fields}>
          <p className="lite-paragraph">{t.profile.description()}</p>
          <Box sx={styles.nameField}>
            <TextField
              ariaDescribedBy={
                nameAvailability.isChecking ? nameStatusId : undefined
              }
              errorMessage={errors.skillName || nameAvailability.error}
              isReadOnly={isNameAndDescriptionReadOnly}
              isFullWidth
              label={t.fields.expertAgentName()}
              onChange={handleSkillNameChange}
              placeholder={t.placeholders.expertAgentName()}
              value={context.data.skillName}
            />
            {nameAvailability.isChecking && (
              <Box
                component="p"
                id={nameStatusId}
                role="status"
                sx={styles.nameAvailability}
              >
                <span aria-hidden="true">
                  <CircularProgress />
                </span>
                <span>{t.profile.checkingName()}</span>
              </Box>
            )}
          </Box>
          <TextField
            errorMessage={errors.description}
            isReadOnly={isNameAndDescriptionReadOnly}
            hint={t.hints.description()}
            HintLinkComponent={descriptionGuidanceTooltip}
            isFullWidth
            isMultiline
            label={t.fields.description()}
            onChange={handleDescriptionChange}
            placeholder={t.placeholders.description()}
            value={context.data.description}
          />
          <Box sx={styles.fieldWithHint}>
            <Select
              errorMessage={errors.categoryId}
              isFullWidth
              label={t.fields.category()}
              onChange={handleCategoryChange}
              options={categoryOptions}
              value={context.data.categoryId}
            />
          </Box>
          <Box sx={styles.systemInstructionField}>
            <TextField
              errorMessage={errors.systemInstruction}
              hint={t.hints.systemInstruction()}
              isFullWidth
              isMultiline
              label={t.fields.systemInstruction()}
              onChange={handleSystemInstructionChange}
              placeholder={t.placeholders.systemInstruction()}
              value={context.data.systemInstruction}
            />
            <p className="character-count">
              {context.data.systemInstruction.length} characters
            </p>
          </Box>
        </Box>
      </Form>
    </Box>
  );
}
