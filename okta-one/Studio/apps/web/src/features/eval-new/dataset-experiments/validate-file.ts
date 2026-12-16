import type { FileValidation } from "./upload-validation";

export function validateFile(
  file: File,
  onResult: (result: FileValidation) => void,
) {
  const worker = new Worker(
    new URL("./dataset-validation.worker.ts", import.meta.url),
  );
  worker.onmessage = (event: MessageEvent<FileValidation>) => {
    onResult(event.data);
    worker.terminate();
  };
  worker.onerror = () => {
    onResult({ count: 0, code: "INVALID_CSV" });
    worker.terminate();
  };
  worker.postMessage(file);
  return () => worker.terminate();
}
