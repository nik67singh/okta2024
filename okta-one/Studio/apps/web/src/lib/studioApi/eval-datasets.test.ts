import {
  parseDatasetExperiments,
  parseEvalDatasets,
  parseUploadedDataset,
  parseEvalRunStatus,
} from "./eval-datasets";

it("retains description and original experiment configuration", () => {
  const configuration = {
    description: "Original run",
    skill_ids: ["agent"],
    skill_names: ["Support"],
    eval_type: "routing_quality",
  };
  expect(
    parseDatasetExperiments([{ id: "session", ...configuration }])[0],
  ).toMatchObject(configuration);
  expect(
    parseEvalRunStatus({
      eval_id: "eval",
      dataset_id: "dataset",
      status: "completed",
      total: 1,
      completed: 1,
      ...configuration,
    }),
  ).toMatchObject({ dataset_id: "dataset", ...configuration });
  expect(() =>
    parseDatasetExperiments([{ id: "session", skill_ids: [1] }]),
  ).toThrow();
});

it("preserves counts, nullable metadata, and legacy dataset responses", () => {
  const rows = [
    { id: "1", example_count: 0, uploaded_by: null },
    { id: "2", session_count: 3 },
  ];
  expect(parseEvalDatasets(rows)).toEqual(rows);
});

it("validates embedded previews without requiring a session ID or conflating totals", () => {
  const preview = {
    id: null,
    eval_id: "job",
    name: "routing-eval-Dex_Info-1790459582",
    created_at: "2026-09-27T00:00:00Z",
    skill_ids: ["agent"],
    eval_type: "routing_quality",
    status: "running",
    completed: 0,
    total: 10,
  };
  const [dataset] = parseEvalDatasets([
    { id: "dataset", experiment_count: 56, experiments: [preview] },
  ]);
  expect(dataset.experiment_count).toBe(56);
  expect(dataset.experiments).toEqual([preview]);
  expect(
    parseEvalDatasets([{ id: "empty", experiments: [] }])[0].experiments,
  ).toEqual([]);
  expect(parseEvalDatasets([{ id: "legacy" }])[0].experiments).toBeUndefined();
});
it.each([
  { id: "session" },
  { eval_id: "job", skill_ids: [1] },
  { eval_id: "job", completed: -1 },
  { eval_id: "job", metrics: { correctness: 2 } },
])("rejects malformed preview %j", (preview) => {
  expect(() =>
    parseEvalDatasets([{ id: "dataset", experiments: [preview] }]),
  ).toThrow();
});

it("validates optional dataset update timestamps without inventing them", () => {
  expect(
    parseEvalDatasets([{ id: "1", updated_at: "2026-09-27T10:00:00Z" }])[0]
      .updated_at,
  ).toBe("2026-09-27T10:00:00Z");
  expect(
    parseEvalDatasets([{ id: "1", uploaded_at: "2026-09-20" }])[0].updated_at,
  ).toBeUndefined();
  expect(() => parseEvalDatasets([{ id: "1", updated_at: 123 }])).toThrow();
});

it.each([{}, null, [{ name: "missing id" }], [{ id: "1", example_count: -1 }]])(
  "rejects malformed dataset data %j",
  (data) => {
    expect(() => parseEvalDatasets(data)).toThrow();
  },
);

it("validates and maps the existing upload response without inventing audit metadata", () => {
  expect(
    parseUploadedDataset({
      dataset_id: "id",
      name: "Dataset",
      examples_created: 2,
    }),
  ).toEqual({ id: "id", name: "Dataset", example_count: 2 });
});
it.each([null, {}, { dataset_id: "id", name: "Name", examples_created: -1 }])(
  "rejects invalid upload metadata %j",
  (data) => {
    expect(() => parseUploadedDataset(data)).toThrow();
  },
);

it("preserves inline metrics, signed deltas, and distinct evaluation IDs", () => {
  const row = {
    id: "session",
    eval_id: "eval",
    previous_eval_id: "previous",
    metrics: { routing_accuracy: 0, correctness: 1, hallucination: 0.8 },
    delta: { routing_accuracy: -0.1, correctness: 0, hallucination: 0.2 },
  };
  expect(parseDatasetExperiments([row])).toEqual([row]);
});
it("accepts legacy null and partial metrics without inventing scores", () => {
  expect(
    parseDatasetExperiments([
      { id: "legacy", metrics: null, delta: null },
      { id: "partial", metrics: { correctness: 0.9 } },
    ]),
  ).toEqual([
    { id: "legacy", metrics: null, delta: null },
    { id: "partial", metrics: { correctness: 0.9 } },
  ]);
});
it.each([-0.1, 1.1, "0.8", Infinity])(
  "rejects an invalid inline score %s",
  (score) => {
    expect(() =>
      parseDatasetExperiments([
        { id: "session", metrics: { correctness: score } },
      ]),
    ).toThrow();
  },
);
