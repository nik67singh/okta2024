import { render } from "@testing-library/react";
import { DocumentLanguage } from "./DocumentLanguage";

it("uses the browser's preferred language for the document", () => {
  const initialLanguage = document.documentElement.lang;
  const languages = jest
    .spyOn(navigator, "languages", "get")
    .mockReturnValue(["fr-CA"]);

  try {
    render(<DocumentLanguage />);
    expect(document.documentElement.lang).toBe("fr-CA");
  } finally {
    languages.mockRestore();
    document.documentElement.lang = initialLanguage;
  }
});
