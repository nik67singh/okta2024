import { useCallback, type ChangeEvent, type FormEvent } from "react";
import { Box, Form, TextField } from "@okta/odyssey-react-mui";
import { collectionTranslations as t } from "../translations";
import type { CollectionDraft, SetupErrors, SetupField } from "../types";
import { setupSectionStyles as styles } from "./SetupSection.styles";

type SetupSectionProps = {
  data: Pick<CollectionDraft, "description" | "name">;
  errors: SetupErrors;
  isReadOnly?: boolean;
  onChange: (update: Partial<CollectionDraft>) => void;
  onClearError: (field: SetupField) => void;
};

export function SetupSection({
  data,
  errors,
  isReadOnly = false,
  onChange,
  onClearError,
}: SetupSectionProps) {
  const handleSubmit = useCallback((event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
  }, []);

  const handleNameChange = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      if (isReadOnly) return;
      onClearError("name");
      onChange({ name: event.target.value });
    },
    [isReadOnly, onChange, onClearError],
  );

  const handleDescriptionChange = useCallback(
    (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
      if (isReadOnly) return;
      onClearError("description");
      onChange({ description: event.target.value });
    },
    [isReadOnly, onChange, onClearError],
  );

  return (
    <Box sx={styles.formLayout}>
      <Form
        isFullWidth
        name="collection-setup"
        noValidate
        onSubmit={handleSubmit}
      >
        <Box sx={styles.fields}>
          <Box sx={styles.nameField}>
            <TextField
              errorMessage={errors.name}
              isFullWidth
              isReadOnly={isReadOnly}
              label={t.fields.name()}
              onChange={handleNameChange}
              placeholder={t.placeholders.name()}
              value={data.name}
            />
          </Box>
          <TextField
            errorMessage={errors.description}
            isFullWidth
            isMultiline
            isReadOnly={isReadOnly}
            label={t.fields.description()}
            onChange={handleDescriptionChange}
            placeholder={t.placeholders.description()}
            value={data.description}
          />
        </Box>
      </Form>
    </Box>
  );
}
