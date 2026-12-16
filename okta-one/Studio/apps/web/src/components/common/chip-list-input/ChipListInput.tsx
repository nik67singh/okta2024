import {
  useCallback,
  useRef,
  useState,
  type ChangeEvent,
  type RefObject,
} from "react";
import InputBase from "@mui/material/InputBase";
import { Box, Button, Tag } from "@okta/odyssey-react-mui";
import { OdysseyField } from "@/components/common/odyssey-field";
import { splitListValue } from "@/lib/split-list-value";
import { UploadIcon } from "@okta/odyssey-react-mui/icons";
import { chipListInputStyles as styles } from "./ChipListInput.styles";

// One list input for every "add many values" field in the editor. Each Add takes
// a single value. Many values come from a CSV upload, which is always split on
// commas, so the upload reads one comma-separated line of IDs.
export function ChipListInput({
  label,
  items,
  onChange,
  placeholder,
  hint,
  errorMessage,
  isOptional = false,
  allowCsvUpload = true,
  addLabel,
  uploadLabel,
}: {
  label: string;
  items: string[];
  onChange: (items: string[]) => void;
  placeholder?: string;
  hint?: string;
  errorMessage?: string;
  isOptional?: boolean;
  allowCsvUpload?: boolean;
  addLabel: string;
  uploadLabel: string;
}) {
  const [draft, setDraft] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const addValues = useCallback(
    (values: string[]) => {
      onChange(Array.from(new Set([...items, ...values])));
    },
    [items, onChange],
  );

  const handleAdd = useCallback(() => {
    const value = draft.trim();
    if (value) addValues([value]);
    setDraft("");
  }, [addValues, draft]);

  const handleRemove = useCallback(
    (item: string) => onChange(items.filter((entry) => entry !== item)),
    [items, onChange],
  );

  // Only .csv files are accepted. Values are separated by commas or by line
  // breaks (LF or CRLF), so a one-column CSV with one ID per line imports as
  // one value per line, while other characters stay inside the value.
  const handleFileUpload = useCallback(
    (event: ChangeEvent<HTMLInputElement>) => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (!file || !file.name.toLowerCase().endsWith(".csv")) return;
      const reader = new FileReader();
      reader.onload = (evt) => {
        addValues(splitListValue(String(evt.target?.result ?? "")));
      };
      reader.readAsText(file);
    },
    [addValues],
  );

  // Odyssey's Field renders the label row (label, Optional marker, hint) above
  // the control and the error below it. The label row spans the whole field, so
  // the Optional marker lines up with the other inputs' right edge, and only
  // the text box shares its row with the Add/Upload buttons.
  return (
    <Box sx={styles.section}>
      <OdysseyField
        errorMessage={errorMessage}
        fieldType="single"
        hasVisibleLabel
        hint={hint}
        isFullWidth
        isOptional={isOptional}
        label={label}
        renderFieldComponent={({
          ariaDescribedBy,
          errorMessageElementId,
          id,
          labelElementId,
        }) => (
          <Box sx={styles.inlineAction}>
            <InputBase
              aria-describedby={ariaDescribedBy}
              id={id}
              inputProps={{
                "aria-errormessage": errorMessageElementId,
                "aria-labelledby": labelElementId,
              }}
              onChange={(event) => setDraft(event.target.value)}
              placeholder={items.length ? undefined : placeholder}
              required={!isOptional}
              sx={styles.chipField}
              value={draft}
            />
            <ChipListActions
              addLabel={addLabel}
              allowCsvUpload={allowCsvUpload}
              canAdd={!!draft.trim()}
              fileInputRef={fileInputRef}
              onAdd={handleAdd}
              onFileUpload={handleFileUpload}
              uploadLabel={uploadLabel}
            />
          </Box>
        )}
      />
      {items.length > 0 && (
        <Box sx={styles.tagRow}>
          {items.map((item) => (
            <Tag
              key={item}
              label={item}
              onRemove={() => handleRemove(item)}
            />
          ))}
        </Box>
      )}
    </Box>
  );
}

function ChipListActions({
  addLabel,
  allowCsvUpload,
  canAdd,
  fileInputRef,
  onAdd,
  onFileUpload,
  uploadLabel,
}: {
  addLabel: string;
  allowCsvUpload: boolean;
  canAdd: boolean;
  fileInputRef: RefObject<HTMLInputElement | null>;
  onAdd: () => void;
  onFileUpload: (event: ChangeEvent<HTMLInputElement>) => void;
  uploadLabel: string;
}) {
  return (
    <Box sx={styles.actions}>
      <Button
        isDisabled={!canAdd}
        label={addLabel}
        onClick={onAdd}
        variant="primary"
      />
      {allowCsvUpload && (
        <>
          <Button
            startIcon={<UploadIcon />}
            tooltipText={uploadLabel}
            onClick={() => fileInputRef.current?.click()}
            variant="secondary"
          />
          <input
            accept=".csv,text/csv"
            aria-label={uploadLabel}
            hidden
            onChange={onFileUpload}
            ref={fileInputRef}
            type="file"
          />
        </>
      )}
    </Box>
  );
}
