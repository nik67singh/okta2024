import { validateCsv, type FileValidation } from "./upload-validation";

self.onmessage = async (event: MessageEvent<File>) => {
  let result: FileValidation;
  try {
    const bytes = await event.data.arrayBuffer();
    const text = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    result = validateCsv(text);
  } catch {
    result = { count: 0, code: "INVALID_ENCODING" };
  }
  self.postMessage(result);
};
