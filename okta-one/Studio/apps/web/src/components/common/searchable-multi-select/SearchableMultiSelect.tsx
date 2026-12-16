"use client";

import { useCallback, useMemo } from "react";
import MuiAutocomplete, {
  createFilterOptions,
  type AutocompleteRenderInputParams,
} from "@mui/material/Autocomplete";
import MuiCheckbox from "@mui/material/Checkbox";
import InputBase from "@mui/material/InputBase";
import { Box } from "@okta/odyssey-react-mui";
import { OdysseyField } from "@/components/common/odyssey-field";
import { splitListValue } from "@/lib/split-list-value";
import { AddIcon } from "@okta/odyssey-react-mui/icons";
import { searchableMultiSelectStyles as styles } from "./SearchableMultiSelect.styles";
import { searchableMultiSelectTranslations as t } from "./translations";

export type SearchableMultiSelectOption = {
  description?: string;
  label: string;
  value: string;
};

type ListItem = SearchableMultiSelectOption & { isCreate?: boolean };

export type SearchableMultiSelectProps = {
  errorMessage?: string;
  hint?: string;
  // Lets users add values that are not in `options` from the search text.
  isCustomValueAllowed?: boolean;
  isOptional?: boolean;
  label: string;
  onChange: (values: string[]) => void;
  options: readonly SearchableMultiSelectOption[];
  placeholder?: string;
  value: readonly string[];
};

const filterByLabel = createFilterOptions<ListItem>({
  stringify: (option) => `${option.label} ${option.value}`,
});

// A multi-select that combines search, a checkbox per option, and (optionally)
// custom values. Selected values stay in the list, checked, so they can be
// unchecked from the menu as well as from their chips.
export function SearchableMultiSelect({
  errorMessage,
  hint,
  isCustomValueAllowed = false,
  isOptional = false,
  label,
  onChange,
  options,
  placeholder,
  value,
}: SearchableMultiSelectProps) {
  // Custom values are not in `options`, but must still render as checked rows
  // and readable chips, so they join the list after the configured options.
  const items = useMemo<ListItem[]>(() => {
    const known = new Set(options.map((option) => option.value));
    const custom = value
      .filter((item) => !known.has(item))
      .map((item) => ({ label: item, value: item }));
    return [...options, ...custom];
  }, [options, value]);

  const selectedItems = useMemo(() => {
    const byValue = new Map(items.map((item) => [item.value, item]));
    return value.flatMap((item) => byValue.get(item) ?? []);
  }, [items, value]);

  const filterOptions = useCallback(
    (
      candidates: ListItem[],
      state: Parameters<typeof filterByLabel>[1],
    ): ListItem[] => {
      const filtered = filterByLabel(candidates, state);
      const typed = state.inputValue.trim();
      if (!isCustomValueAllowed || !typed) return filtered;
      const lowered = typed.toLowerCase();
      const alreadyListed = candidates.some(
        (item) =>
          item.value.toLowerCase() === lowered ||
          item.label.toLowerCase() === lowered,
      );
      // The add row goes last, so Enter on a partial match picks the match.
      return alreadyListed
        ? filtered
        : [...filtered, { isCreate: true, label: typed, value: typed }];
    },
    [isCustomValueAllowed],
  );

  const handleChange = useCallback(
    (_event: unknown, next: Array<ListItem | string>) => {
      // Typed text arrives as a string (Enter in free-text mode). A pasted
      // "a, b" becomes two values, since stored lists are comma-separated.
      const values = next.flatMap((item) =>
        typeof item === "string" ? splitListValue(item) : [item.value],
      );
      onChange(Array.from(new Set(values)));
    },
    [onChange],
  );

  const renderInput = useCallback(
    // MUI's label props only carry the input id, which Field takes directly.
    ({
      InputLabelProps: _labelProps,
      InputProps,
      ...params
    }: AutocompleteRenderInputParams) => (
      <OdysseyField
        errorMessage={errorMessage}
        fieldType="single"
        hasVisibleLabel
        hint={hint}
        id={params.id}
        isFullWidth
        isOptional={isOptional}
        label={label}
        renderFieldComponent={({
          ariaDescribedBy,
          errorMessageElementId,
          id,
          labelElementId,
        }) => (
          <InputBase
            {...params}
            {...InputProps}
            aria-describedby={ariaDescribedBy}
            id={id}
            inputProps={{
              ...params.inputProps,
              "aria-errormessage": errorMessageElementId,
              "aria-labelledby": labelElementId,
            }}
            placeholder={selectedItems.length ? undefined : placeholder}
            required={!isOptional}
          />
        )}
      />
    ),
    [errorMessage, hint, isOptional, label, placeholder, selectedItems.length],
  );

  return (
    <MuiAutocomplete<ListItem, true, false, boolean>
      clearText={t.clear()}
      closeText={t.close()}
      disableCloseOnSelect
      filterOptions={filterOptions}
      filterSelectedOptions={false}
      freeSolo={isCustomValueAllowed}
      fullWidth
      getOptionKey={(option) =>
        typeof option === "string"
          ? option
          : `${option.isCreate}-${option.value}`
      }
      getOptionLabel={(option) =>
        typeof option === "string" ? option : option.label
      }
      isOptionEqualToValue={(option, selected) =>
        option.value === selected.value
      }
      multiple
      noOptionsText={t.noOptions()}
      onChange={handleChange}
      openText={t.open()}
      options={items}
      renderInput={renderInput}
      renderOption={({ key, ...optionProps }, option, { selected }) => (
        <li
          key={key}
          {...optionProps}
        >
          {option.isCreate ? (
            <Box sx={styles.createOption}>
              <AddIcon aria-hidden />
              {t.addCustom(option.label)}
            </Box>
          ) : (
            <Box sx={styles.option}>
              <MuiCheckbox
                aria-hidden
                checked={selected}
                disableRipple
                // Odyssey's theme leaves the unchecked icon as a Fragment, and
                // MUI passes it a fontSize prop that a Fragment rejects.
                icon={<span />}
                sx={styles.checkbox}
                tabIndex={-1}
              />
              <Box sx={styles.optionText}>
                <span>{option.label}</span>
                {option.description ? (
                  <Box
                    component="span"
                    sx={styles.optionDescription}
                  >
                    {option.description}
                  </Box>
                ) : null}
              </Box>
            </Box>
          )}
        </li>
      )}
      value={selectedItems}
    />
  );
}
