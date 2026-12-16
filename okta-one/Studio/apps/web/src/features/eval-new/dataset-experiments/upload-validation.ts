import Papa from "papaparse";

import {
  MAX_DATASET_QUESTIONS,
  OPTIONAL_DATASET_COLUMNS,
} from "./upload-constants";
export type FileValidation = {
  count: number;
  code?:
    | "INVALID_FILE_COUNT"
    | "INVALID_FILE_TYPE"
    | "FILE_TOO_LARGE"
    | "INVALID_ENCODING"
    | "INVALID_CSV"
    | "EMPTY_FILE"
    | "TOO_MANY_ROWS"
    | "MISSING_REQUIRED_COLUMNS"
    | "UNSUPPORTED_COLUMNS"
    | "BLANK_REQUIRED_CELLS";
  missing?: string[];
  unsupported?: string[];
};

export function validateCsv(text: string): FileValidation {
  let headers: string[] | undefined;
  let input = -1;
  let output = -1;
  let count = 0;
  let invalid = false;
  let blank = false;
  // Which columns hold data, to tell a stray unnamed column from a trailing empty one.
  const filled = new Set<number>();
  Papa.parse<string[]>(text, {
    delimiter: ",",
    skipEmptyLines: true,
    step: (result, parser) => {
      if (result.errors.length) invalid = true;
      if (!headers) {
        headers = result.data.map((header) => header.trim().toLowerCase());
        invalid ||= new Set(headers).size !== headers.length;
        input =
          ["input", "question", "messages", "user_input"]
            .map((key) => headers!.indexOf(key))
            .find((index) => index >= 0) ?? -1;
        output =
          ["expected_output", "output", "expected_answer", "reference_answer"]
            .map((key) => headers!.indexOf(key))
            .find((index) => index >= 0) ?? -1;
        return;
      }
      count++;
      invalid ||= result.data.length > headers.length;
      blank ||= !result.data[input]?.trim() || !result.data[output]?.trim();
      result.data.forEach((cell, index) => {
        if (cell?.trim()) filled.add(index);
      });
      if (count > MAX_DATASET_QUESTIONS) parser.abort();
    },
  });
  if (count > MAX_DATASET_QUESTIONS) return { count, code: "TOO_MANY_ROWS" };
  if (invalid) return { count, code: "INVALID_CSV" };
  if (!count) return { count, code: "EMPTY_FILE" };
  const missing = [
    ...(input < 0 ? ["input (or question)"] : []),
    ...(output < 0 ? ["expected_output"] : []),
  ];
  if (missing.length)
    return { count, code: "MISSING_REQUIRED_COLUMNS", missing };
  // Only the required columns and the optional ones the runner reads are accepted. A second
  // input/output alias counts as unsupported: only one is used, the other would be dropped.
  // An unnamed column is unsupported only when it holds data (spreadsheets add empty ones).
  const unsupported = headers!.flatMap((header, index) =>
    index === input ||
    index === output ||
    (OPTIONAL_DATASET_COLUMNS as readonly string[]).includes(header) ||
    (!header && !filled.has(index))
      ? []
      : [header || "(no header)"],
  );
  if (unsupported.length)
    return { count, code: "UNSUPPORTED_COLUMNS", unsupported };
  if (blank) return { count, code: "BLANK_REQUIRED_CELLS" };
  return { count };
}
