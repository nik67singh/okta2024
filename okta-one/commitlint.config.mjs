import commitlintRules from "@commitlint/rules";

const subjectCase = commitlintRules["subject-case"];
const JIRA_PREFIX = /^BTGAI-[0-9]+\s+-\s+/;

const jiraAwareSubjectCase = (parsed, when, cases) =>
  subjectCase(
    {
      ...parsed,
      subject: parsed.subject?.replace(JIRA_PREFIX, ""),
    },
    when,
    cases,
  );

export default {
  extends: ["@commitlint/config-conventional"],
  plugins: [
    {
      rules: {
        "jira-aware-subject-case": jiraAwareSubjectCase,
      },
    },
  ],
  rules: {
    "subject-case": [0],
    "jira-aware-subject-case": [
      2,
      "never",
      ["sentence-case", "start-case", "pascal-case", "upper-case"],
    ],
  },
};
