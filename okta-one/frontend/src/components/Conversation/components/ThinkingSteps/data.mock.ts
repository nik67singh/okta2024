export const singleStep: ThinkingStep[] = [
  { node: 'understand_request', text: 'Understanding your request' },
];

export const manySteps: ThinkingStep[] = [
  ...singleStep,
  { node: 'search_knowledge', text: 'Searching the knowledge base' },
  { node: 'review_sources', text: 'Reviewing relevant policy documents' },
  { node: 'check_details', text: 'Checking the details against your question' },
  { node: 'prepare_response', text: 'Preparing a response with sources' },
];

export const longTextSteps: ThinkingStep[] = [
  {
    node: 'review_policy',
    text: 'Reviewing the employee time-off policy and regional holiday calendar to understand how available leave, upcoming holidays, and accrual dates apply to your request.',
  },
  {
    node: 'compare_sources',
    text: 'Comparing information across the benefits guide and the latest policy updates so the response includes the relevant requirements and links to supporting documentation.',
  },
  { node: 'prepare_response', text: 'Preparing your answer' },
];

export const fallbackText = 'Reviewing the available information';
