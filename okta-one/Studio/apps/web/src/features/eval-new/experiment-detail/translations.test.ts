import { percent, resultText } from "./translations";

it("uses a dash for missing experiment values without hiding zero scores", () => {
  expect(resultText("missing")).toBe("-");
  expect(percent(undefined)).toBe("-");
  expect(percent(null)).toBe("-");
  expect(percent(0)).toBe("0%");
});
