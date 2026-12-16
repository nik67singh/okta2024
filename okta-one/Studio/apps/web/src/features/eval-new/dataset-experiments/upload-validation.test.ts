import { validateCsv } from "./upload-validation";

it.each([
  ["input,expected_output\nhello,world", undefined],
  ["\ufeffquestion,expected_answer\nhello,world", undefined],
  ['input,expected_output\n"hello, there","line 1\nline 2"', undefined],
  ["input,expected_output,expected_skill\nhello,world", undefined],
  ["input,expected_output,Expected_Skill,followup_message\na,b,c,d", undefined],
  ["input,expected_output,\nhello,world,", undefined],
  ["input,expected_output,country\nhello,world,US", "UNSUPPORTED_COLUMNS"],
  ["input,expected_output,\nhello,world,stray", "UNSUPPORTED_COLUMNS"],
  ["input,expected_output\n", "EMPTY_FILE"],
  ["question\nhello", "MISSING_REQUIRED_COLUMNS"],
  ["input,expected_output\nhello,", "BLANK_REQUIRED_CELLS"],
  ["input,expected_output\nhello", "BLANK_REQUIRED_CELLS"],
  ["input,input,expected_output\na,b,c", "INVALID_CSV"],
  ['input,expected_output\n"unterminated,answer', "INVALID_CSV"],
  ["input,expected_output\na,b,c", "INVALID_CSV"],
])("validates %s", (csv, code) => {
  expect(validateCsv(csv).code).toBe(code);
});

it("enforces 500 questions and stops at 501", () => {
  expect(validateCsv("input,expected_output\n" + "a,b\n".repeat(500))).toEqual({
    count: 500,
  });
  expect(validateCsv("input,expected_output\n" + "a,b\n".repeat(1000))).toEqual(
    { count: 501, code: "TOO_MANY_ROWS" },
  );
});

it("uses API alias precedence and names missing columns", () => {
  expect(validateCsv("question,output\n,world").code).toBe(
    "BLANK_REQUIRED_CELLS",
  );
  expect(validateCsv("topic\nhello").missing).toEqual([
    "input (or question)",
    "expected_output",
  ]);
});

it("names every column the runner does not read (BTGAI-3771)", () => {
  expect(validateCsv("input,expected_output,country,notes\na,b,US,x")).toEqual({
    count: 1,
    code: "UNSUPPORTED_COLUMNS",
    unsupported: ["country", "notes"],
  });
});

it("treats a second input alias as unsupported, since only one is used", () => {
  expect(validateCsv("input,question,output\n,hello,world")).toEqual({
    count: 1,
    code: "UNSUPPORTED_COLUMNS",
    unsupported: ["question"],
  });
});

it("names a stray unnamed column, and reports missing columns first", () => {
  expect(validateCsv("input,expected_output,\na,b,c").unsupported).toEqual([
    "(no header)",
  ]);
  expect(validateCsv("input,country\na,b").code).toBe(
    "MISSING_REQUIRED_COLUMNS",
  );
});
