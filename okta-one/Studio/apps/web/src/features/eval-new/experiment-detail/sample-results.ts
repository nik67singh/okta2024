export type SampleResult = {
  id: number;
  question: string;
  expected: string;
  actual: string;
  answer: string;
  correctness: number;
  hallucination: number;
  flags: string;
  status: "Success" | "Fail";
};

const questions = [
  "Customer is asking for a DPA - do we need to sign one?",
  "My customer in Singapore is asking whether they can use local hosting.",
  "Does a customer ever need a legally separate DPA?",
  "How do I determine where a customer's local data protection rules apply?",
  "What's the difference between a country-specific DPA addendum and the standard one?",
  "What's Okta's standard BAA template for healthcare customers?",
  "What are Okta's data residency commitments for customers?",
  "What is a Business Associate Agreement (BAA), and when is it needed?",
  "What is a Data Processing Agreement (DPA), and when is it required?",
  "A prospect's security questionnaire is asking us to name supporting documents.",
  "Can we share our privacy terms with a partner?",
  "How does sales find the latest compliance report?",
];

export const sampleResults: SampleResult[] = questions.map(
  (question, index) => ({
    id: index + 1,
    question,
    expected: index === 10 ? "partner" : "sales",
    actual:
      index === 9 ? "legal-escalation" : index === 10 ? "partner" : "sales",
    answer:
      "Sample answer for this question. Real experiment responses are not connected yet.",
    correctness: index % 4 === 0 ? 60 : index % 3 === 0 ? 80 : 100,
    hallucination: index % 5 === 1 ? 20 : 0,
    flags:
      index === 4
        ? "Answer not in the docs"
        : index === 9
          ? "Misrouted · No context retrieved"
          : "-",
    status: index % 4 === 0 || index % 5 === 1 ? "Fail" : "Success",
  }),
);

export const sampleAgents = [
  {
    name: "privacy",
    questions: 93,
    routing: "0%",
    correctness: "-",
    hallucination: "-",
    readiness: "Not scored · System errors",
  },
  {
    name: "partner",
    questions: 68,
    routing: "0%",
    correctness: "-",
    hallucination: "-",
    readiness: "Not scored · System errors",
  },
  {
    name: "legal-escalation",
    questions: 37,
    routing: "0%",
    correctness: "-",
    hallucination: "-",
    readiness: "Not scored · System errors",
  },
  {
    name: "product-marketing-ip",
    questions: 160,
    routing: "93.1%",
    correctness: "92%",
    hallucination: "10%",
    readiness: "Meets targets",
  },
  {
    name: "sales",
    questions: 110,
    routing: "99.1%",
    correctness: "85%",
    hallucination: "9%",
    readiness: "Meets targets",
  },
  {
    name: "public-sector",
    questions: 32,
    routing: "100%",
    correctness: "87%",
    hallucination: "5%",
    readiness: "Meets targets",
  },
];

export const sampleFailures = [
  {
    name: "System error",
    count: 179,
    meaning: "The run failed and produced no usable answer.",
  },
  {
    name: "Routing accuracy",
    count: 186,
    meaning: "The expected coworker skill was not invoked.",
  },
  {
    name: "Wrong coworker skill answered",
    count: 6,
    meaning: "Another coworker skill answered the question.",
  },
  {
    name: "No coworker skill routed",
    count: 179,
    meaning: "No coworker skill claimed the question.",
  },
  {
    name: "Wrong coworker skill routed",
    count: 1,
    meaning: "The expected coworker skill was never invoked.",
  },
  {
    name: "Correctness & hallucination",
    count: 213,
    meaning: "Answers did not meet scoring targets.",
  },
  {
    name: "Blocked by safety filter",
    count: 1,
    meaning: "A safety filter stopped the response.",
  },
  {
    name: "Human review interruption",
    count: 0,
    meaning: "The run paused for a person.",
  },
  {
    name: "Answer not in the docs",
    count: 4,
    meaning: "Retrieved context did not cover the question.",
  },
  {
    name: "No knowledge found",
    count: 186,
    meaning: "Retrieval returned no supporting knowledge base.",
  },
  {
    name: "Unsupported claims",
    count: 22,
    meaning: "The evaluator identified unsupported claims.",
  },
];
