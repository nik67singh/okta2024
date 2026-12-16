/** @jest-environment node */
import { GET } from "./route";

it("serves a UTF-8 CSV attachment with canonical upload headers", async () => {
  const response = GET();
  expect(response.status).toBe(200);
  expect(response.headers.get("content-type")).toBe("text/csv; charset=utf-8");
  expect(response.headers.get("content-disposition")).toBe(
    'attachment; filename="golden-dataset.csv"',
  );
  expect(await response.text()).toBe(
    "input,expected_output,expected_skill\r\n",
  );
});
