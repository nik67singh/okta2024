import type { Meta, StoryObj } from "@storybook/nextjs";
import { Box, MenuItem, Status, Tooltip } from "@okta/odyssey-react-mui";
import MuiBox from "@mui/material/Box";
import {
  CloseCircleFilledIcon,
  WarningFilledIcon,
} from "@okta/odyssey-react-mui/icons";

import { ListingPageTemplate } from "./ListingPageTemplate";
import { listingStorybookTranslations } from "./storybook-translations";
import type { ListingColumn, ListingFilter } from "./types";

type AgentStoryRow = {
  category: string;
  collection: string | null;
  description: string;
  id: string;
  issueSeverity: "error" | "none" | "warning";
  issueText: string;
  name: string;
  owner: string;
  status: "active" | "draft";
  updatedAt: string;
};

type AgentStoryApiData = {
  items: AgentStoryRow[];
};

const missingConfigurationIssue =
  listingStorybookTranslations.issues.missingConfiguration();
const noWarningsIssue = listingStorybookTranslations.issues.noWarnings();
const reviewGuardrailsIssue =
  listingStorybookTranslations.issues.reviewGuardrails();

const storyRows = [
  {
    id: "7a9516b4-5be0-4e57-b19c-d5b0880a2847",
    name: "compliance-ethics",
    description:
      "Handles all questions about regulatory compliance, trade regulations, and ethics policies. Must handle requests to validate Export Control Classification Numbers (ECCN), questions about GovCloud ITAR compliance, and signing supplier codes of conduct containing forced labor attestations. Covers general gifts & entertainment (G&E) exceptions and sanctions screening (e.g., Russia/Israel deals).\nNegative Constraints: Do NOT route personal Conflict of Interest (COI) disclosures, undisclosed stock, or family relationships in deals here (use escalation-confidential). Do NOT route equity or ESPP tax questions here.",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Compliance Docs",
    updatedAt: "2026-06-11T00:03:56.583350",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "4064b54f-2e7f-4005-aa03-6cd7d1238243",
    name: "equity-compensation",
    description:
      "Handles all employee equity compensation programs. Covers RSUs, refresh grant timing in E*Trade, vesting schedules, ESPP enrollment, and general questions explaining the tax implications of holding vs. selling ESPP shares.\nNegative Constraints: Do NOT route tax implications or RSU refresh questions to compliance-ethics or escalation-rfpio.",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Equity Docs",
    updatedAt: "2026-06-11T00:04:52.807686",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "07543be2-b0d7-44ac-a884-86a3cf267b5b",
    name: "escalation-confidential",
    description:
      "Handles highly sensitive, reactive matters requiring confidentiality, internal investigations, or formal legal review. Must handle all personal Conflict of Interest (COI) disclosures, holding undisclosed stock in competitors, personal family relationships in active deals (e.g., brother-in-law), whistleblowing, and situations where external regulators contact employees directly.\nNegative Constraints: Do NOT route these personal COI or exposure questions to compliance-ethics.",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: null,
    updatedAt: "2026-05-29T13:51:21.733414",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "706988f2-fb96-49a8-bf17-cba48b02f6d9",
    name: "escalation-dlc-interpretation",
    description:
      "Handles legal interpretation and enforcement of existing or signed contracts. Covers post-signature disputes, analyzing Most-Favored-Nation (MFN) retroactive clauses, and interpreting SLA remedies (cumulative vs. exclusive).\nNegative Constraints: Do NOT route active pre-signature NDA reviews here (use escalation-dlc-negotiation).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: null,
    updatedAt: "2026-05-29T13:54:11.534458",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "f14348a5-1013-4409-861d-d264607b39e8",
    name: "escalation-dlc-negotiation",
    description:
      "Handles active contract negotiation, redlines, and non-standard agreements prior to signature (e.g., reviewing a customer's NDA for a POC).\nNegative Constraints: Do NOT route regulatory subpoenas or Civil Investigative Demands (CID) here (use escalation-urgent).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: null,
    updatedAt: "2026-05-29T13:53:23.394686",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "4455c2b1-6509-4d82-bd26-448501b95916",
    name: "escalation-procurement",
    description:
      "Handles vendor, supplier, and procurement legal matters. Must handle submitting privacy reviews for evaluating new third-party tools, vendor NDAs, vendor MSAs, and M&A due diligence assistance.\nNegative Constraints: Do NOT route third-party tool evaluations to privacy or equity-compensation.",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: null,
    updatedAt: "2026-05-29T13:52:30.794297",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "0f66de07-712f-4c3a-ad07-ee78faf1ddae",
    name: "escalation-rfpio",
    description:
      "Handles requests for standard customer-facing compliance documentation. Strictly for finding and sharing existing documents like Data Protection Impact Assessments (DPIA) or Okta's Modern Slavery Statement for customers.\nNegative Constraints: Do NOT route ECCN validation, ITAR capabilities, or signing supplier codes of conduct here (use compliance-ethics).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: null,
    updatedAt: "2026-05-29T13:52:44.550987",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "af179ad8-bc74-49cf-bfc7-cdb9a62b50c8",
    name: "escalation-urgent",
    description:
      "Handles severe corporate legal threats, active litigation, and external investigations. Must handle Civil Investigative Demands (CID) from the FTC, regulatory subpoenas, and patent infringement claims.\nNegative Constraints: Do NOT route standard expired COI documents here (use legal-general).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: null,
    updatedAt: "2026-05-29T13:53:35.257176",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "edafeffa-d4b1-4ba9-a0ef-490011b05688",
    name: "Expensepert",
    description:
      "Assists employees with travel and expense related policy queries including reimbursement limits, travel policies, per diem rates, and expense report submission guidelines. Covers employee, vendor, and contractor expense policies.",
    status: "active",
    category: "Finance",
    owner: "emiliano.fausto@okta.com",
    collection: "Collection for EXPENSE_BOT",
    updatedAt: "2026-07-07T15:31:27.944692",
    issueSeverity: "none",
    issueText: noWarningsIssue,
  },
  {
    id: "e988ec1d-3aa4-4cb3-8e0a-0376750186c6",
    name: "hr-knowledge-assistant",
    description:
      "Answers employee questions about HR policies, benefits, leave, PTO, compliance training, job details, and general People Operations topics using country-specific knowledge bases and guided questioning flows.",
    status: "draft",
    category: "People",
    owner: "hrishikesh.kumar@okta.com",
    collection: null,
    updatedAt: "2026-05-25T05:29:59.226773",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "270a41cc-9d83-4836-b3aa-643ce9a03d36",
    name: "Kota",
    description:
      "Handles IT support requests — password resets, software installations, VPN issues, network troubleshooting, device setup, MDM enrollment, application access, hardware requests — and IT policy questions including acceptable use of company devices, personal use of work laptops or phones, approved applications, software licensing, security and compliance policies, and device security requirements. In case of request to fetch any support ticket details, use this skill",
    status: "active",
    category: "IT Support",
    owner: "system",
    collection: "Collection for ask-bt",
    updatedAt: "2026-07-21T19:09:53.217935",
    issueSeverity: "none",
    issueText: noWarningsIssue,
  },
  {
    id: "565e43d3-42bf-4fee-a91e-3da70d476788",
    name: "legal-general",
    description:
      "Handles routine legal operations that do not fit specific skills. Must handle all Certificate of Insurance (COI as document) inquiries, including expired E&O updates, proof of insurance, and legal opinion letters.\nNegative Constraints: Do NOT route expired COI document questions to escalation-urgent.",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal KnowledgeBase",
    updatedAt: "2026-06-11T00:05:40.196403",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "bcc2420f-f8e2-449a-8a56-df097094d5a8",
    name: "Okta One Info",
    description:
      "Handles questions about the assistant (Okta One) itself — its identity, supported topics, current capabilities, and upcoming features on the roadmap.",
    status: "active",
    category: "General Info",
    owner: "akash.chatterjee@okta.com",
    collection: null,
    updatedAt: "2026-06-02T19:38:42.057863",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "680540b6-149e-43f8-8403-f2bc11958478",
    name: "out_of_scope",
    description:
      "Handles non-legal internal inquiries that belong to IT, HR, or Facilities teams. Covers IT support, Salesforce instance outages, password resets, Slack admin requests, non-equity PTO/leave questions, expense reimbursement, and building/office maintenance.\nNegative Constraints: Do NOT route any legal, contract, equity, procurement, or compliance queries here.",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: null,
    updatedAt: "2026-05-29T13:54:45.554661",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "60f45e02-16ed-4a2a-8126-9c53fa2baf62",
    name: "partner",
    description:
      "Handles partner and channel agreements (reseller, distributor, technology partner). Covers IHAP scenarios, partner renewals, and partner order forms.\nNegative Constraints: Do NOT route general patent inquiries here (use product-marketing-ip).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Partner Docs",
    updatedAt: "2026-06-11T00:06:19.978289",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "9d3f7c5a-2e4b-4f8a-b6c1-3e5d7f9a1b4c",
    name: "People Team Escalation",
    description:
      "Expert HR knowledge assistant supporting Okta employees with People Operations(POPS) and HR policy questions across: benefits (healthcare, financial,retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick leave, parental and other leaves of absence; payroll, tax, direct deposit, payslips, time & pay, equity/stock (or queries about the E*TRADE portal), commissions, compensation, salary/job range requests, one-time payments and spot awards; performance management, OARs, SMART goals, appraisals, employee relations, medical accommodations; onboarding, offboarding/involuntary exits, employee data changes (manager, location, job, promotions, transfers, hours, cost center); badge requests, office locations, amenities, meeting rooms, workplace requests; work arrangements, remote/hybrid policies, WFH exceptions, flexible work, home address changes, work location changes; international travel and duty of care, working from abroad, travel support letters and business visa letters; employment verification letters, legal name change, government/national ID, I-9 and right-to-work reverification, immigration/visa, conflict of interest disclosures; gifting policies and Oktappreciate (recognition, one-time and recurring points, Oktaversary, new hire swag); recruiting, employee referrals, recruiting coordination, contractor inquiries and data changes, new contractor requests; Okta University training and workshops, Okta Voice survey, HR reports and HR systems, knowledge article requests, personal data (PII) erasure; Workers Compensation; Okta Core values and Door 2 principles/strategy; and general employment policies.",
    status: "active",
    category: "People",
    owner: "system",
    collection: "Collection for POPS_BOT",
    updatedAt: "2026-02-26T17:59:16.107456",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "8cbbb9f9-cabe-46b6-847f-f72e8be65cc3",
    name: "People Team Knowledge",
    description:
      "Expert HR knowledge assistant supporting Okta employees with People Operations(POPS) and HR policy questions across: benefits (healthcare, financial,retirement/401k, pension, FSA/HSA, Oktawell); time off, PTO, sick leave, parental and other leaves of absence; payroll, tax, direct deposit, payslips, time & pay, equity/stock (or queries about the E*TRADE portal), commissions, compensation, salary/job range requests, one-time payments and spot awards; performance management, OARs, SMART goals, appraisals, employee relations, medical accommodations; onboarding, offboarding/involuntary exits, employee data changes (manager, location, job, promotions, transfers, hours, cost center); badge requests, office locations, amenities, meeting rooms, workplace requests; work arrangements, remote/hybrid policies, WFH exceptions, flexible work, home address changes, work location changes; international travel and duty of care, working from abroad, travel support letters and business visa letters; employment verification letters, legal name change, government/national ID, I-9 and right-to-work reverification, immigration/visa, conflict of interest disclosures; gifting policies and Oktappreciate (recognition, one-time and recurring points, Oktaversary, new hire swag); recruiting, employee referrals, recruiting coordination, contractor inquiries and data changes, new contractor requests; Okta University training and workshops, Okta Voice survey, HR reports and HR systems, knowledge article requests, personal data (PII) erasure; Workers Compensation; Okta Core values and Door 2 principles/strategy; and general employment policies.",
    status: "active",
    category: "People",
    owner: "system",
    collection: "Collection for POPS_BOT",
    updatedAt: "2026-02-26T17:59:16.107456",
    issueSeverity: "none",
    issueText: noWarningsIssue,
  },
  {
    id: "db7a6814-5be7-4577-8d29-f7de9f552016",
    name: "privacy",
    description:
      "Handles data privacy, data protection, and personal data processing (GDPR, CCPA, DSAR, sub-processors, right to erasure).\nNegative Constraints: Do NOT route marketing, customer logo usage, or co-branded webinar questions here (use product-marketing-ip). Do NOT route privacy reviews for evaluating third-party tools here (use escalation-procurement).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Privacy Docs",
    updatedAt: "2026-06-11T00:06:55.750400",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "3db3221b-b035-4a27-b54b-11f14effad75",
    name: "product-marketing-ip",
    description:
      "Handles intellectual property, brand/trademark usage, and marketing legal review. Must handle questions about Okta patents, open-source licensing, use of customer/partner logos (e.g., case studies, co-branded webinars, event materials like Oktane), contest/sweepstakes rules, and third parties using Okta's name/badges.\nNegative Constraints: Do NOT route logo, case study, or co-branded webinar questions to privacy. Do NOT route patent questions to partner.",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Marketing Docs",
    updatedAt: "2026-06-11T00:07:32.286769",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "91467d7e-d38f-46b3-a174-5265ad41c82b",
    name: "public-sector",
    description:
      "Handles government and public sector customer requirements (FedRAMP, StateRAMP, CMMC, IL4/IL5).\nNegative Constraints: Do NOT route marketing or logo usage at events here (use product-marketing-ip). Do NOT route GovCloud ITAR compliance questions here (use compliance-ethics).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Public Sector Docs",
    updatedAt: "2026-06-11T00:08:42.777731",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "0159047e-1432-4c1b-a441-1eb5c06a8e8e",
    name: "Rangoly-test-salesforce",
    description: "This expert agent to test Okta salesforce KB articles",
    status: "draft",
    category: "IT Support",
    owner: "rangoly.jain@okta.com",
    collection: null,
    updatedAt: "2026-06-28T08:20:41.235932",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "36b72a34-c163-4f5f-8ac1-8c1127ac617b",
    name: "Rohith Nexus Skill",
    description: "Nexus test rohit",
    status: "draft",
    category: "General Info",
    owner: "rohith.sheri@okta.com",
    collection: null,
    updatedAt: "2026-06-12T17:24:11.046969",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "535c554c-e4fd-47e0-b545-3104688f96f2",
    name: "Rohith Test",
    description: "Test",
    status: "draft",
    category: "Finance",
    owner: "system",
    collection: null,
    updatedAt: "2026-07-17T20:46:37.219859",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "763facd8-db9e-440e-bfe1-807e7564618f",
    name: "sales",
    description:
      "Handles standard direct commercial customer deals. Covers standard customer NDAs, unmodified MSA terms, and standard order forms.\nNegative Constraints: Do NOT route deemed export, Russia/Israel, or sanctions questions here (use compliance-ethics). Do NOT route active NDA review processes for large companies like TikTok here (use escalation-dlc-negotiation).",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Sales Docs",
    updatedAt: "2026-06-11T00:09:35.168753",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "98222fcc-5151-4cd4-a6a9-aeded66c9ba8",
    name: "ssd-test-response",
    description: "This skill is to test the agent responses",
    status: "draft",
    category: "Legal",
    owner: "sandeep.deolekar@okta.com",
    collection: "Ask Legal Public Sector Docs",
    updatedAt: "2026-06-08T20:40:37.942875",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "8b90f5b9-5aa3-4c24-aa73-8b90b694d829",
    name: "ssp-procurement-assistant",
    description:
      'Handles Strategic Sourcing & Procurement (SS&P) stakeholder questions about procurement policies and processes, Scout project status, PO/PR lookups in Coupa, vendor onboarding and catalog guidance, contract processes, and "how do I…" sourcing tasks. Acts as a guide, not an approver.',
    status: "draft",
    category: "Finance",
    owner: "system-fix",
    collection: "SSP Procurement Docs",
    updatedAt: "2026-07-06T17:55:18.875804",
    issueSeverity: "warning",
    issueText: reviewGuardrailsIssue,
  },
  {
    id: "7c1a457d-53f2-4b49-8163-be10316f668b",
    name: "Test RAG UDP",
    description:
      "Search the internal Okta knowledge base for HR policies, IT documentation, benefits, PTO, expenses, onboarding, and company information.",
    status: "draft",
    category: "General Info",
    owner: "aviral.shukla@okta.com",
    collection: null,
    updatedAt: "2026-06-30T06:46:26.718337",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
  {
    id: "2ea4fd8d-e18c-480d-b7c4-54e1dc56c9d1",
    name: "workday-self-service",
    description:
      "Executes employee self-service transactions in Workday including preferred name changes, employment verification letter generation, and provides guidance on Workday navigation for common employee actions.",
    status: "draft",
    category: "Uncategorized",
    owner: "system",
    collection: null,
    updatedAt: "2026-04-17T23:30:37.038208",
    issueSeverity: "error",
    issueText: missingConfigurationIssue,
  },
] satisfies AgentStoryRow[];

function formatStoryDate(value: string) {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return listingStorybookTranslations.common.notAvailable();
  }

  return new Intl.DateTimeFormat("en-US", {
    day: "2-digit",
    hour: "2-digit",
    hour12: true,
    minute: "2-digit",
    month: "2-digit",
    year: "numeric",
  })
    .format(date)
    .replace(",", "");
}

function AgentNameCell({ row }: { row: AgentStoryRow }) {
  const issueIcon =
    row.issueSeverity === "error" ? (
      <CloseCircleFilledIcon />
    ) : row.issueSeverity === "warning" ? (
      <WarningFilledIcon />
    ) : null;

  return (
    <Box
      sx={{
        alignItems: "center",
        display: "flex",
        gap: 1,
        minInlineSize: 0,
      }}
    >
      {issueIcon ? (
        <Tooltip
          ariaType="description"
          placement="top"
          text={row.issueText}
        >
          <Box
            aria-label={row.issueText}
            component="span"
            role="img"
            sx={{
              color:
                row.issueSeverity === "error" ? "error.main" : "warning.main",
              display: "inline-flex",
              flexShrink: 0,
            }}
          >
            {issueIcon}
          </Box>
        </Tooltip>
      ) : null}
      <MuiBox
        component="a"
        href="#"
        onClick={(event) => event.preventDefault()}
        sx={{
          color: "primary.main",
          maxInlineSize: "100%",
          overflow: "hidden",
          textDecoration: "none",
          textOverflow: "ellipsis",
          whiteSpace: "nowrap",
        }}
      >
        {row.name}
      </MuiBox>
    </Box>
  );
}

const statusSeverityByStatus = {
  active: "success",
  draft: "default",
} as const;

function getStatusLabel(status: AgentStoryRow["status"]) {
  return status === "active"
    ? listingStorybookTranslations.status.active()
    : listingStorybookTranslations.status.draft();
}

const columns: ListingColumn<AgentStoryRow>[] = [
  {
    accessor: (row) => row.name,
    header: listingStorybookTranslations.columns.name(),
    id: "name",
    renderCell: (row) => <AgentNameCell row={row} />,
    sortValue: (row) => row.name,
    width: 240,
  },
  {
    accessor: (row) => row.status,
    header: listingStorybookTranslations.columns.status(),
    id: "status",
    renderCell: (row) => (
      <Status
        label={getStatusLabel(row.status)}
        severity={statusSeverityByStatus[row.status]}
        variant="pill"
      />
    ),
    sortValue: (row) => getStatusLabel(row.status),
    width: 150,
  },
  {
    accessor: (row) => row.description,
    enableSorting: false,
    header: listingStorybookTranslations.columns.description(),
    id: "description",
    renderCell: (row) => (
      <Tooltip
        ariaType="description"
        placement="top"
        text={row.description}
      >
        <Box
          component="span"
          sx={{
            display: "block",
            maxInlineSize: 300,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
          }}
        >
          {row.description}
        </Box>
      </Tooltip>
    ),
    width: 320,
  },
  {
    accessor: (row) => row.category,
    header: listingStorybookTranslations.columns.category(),
    id: "category",
    sortValue: (row) => row.category,
    width: 150,
  },
  {
    accessor: (row) => row.owner,
    header: listingStorybookTranslations.columns.owner(),
    id: "owner",
    sortValue: (row) => row.owner,
    width: 220,
  },
  {
    accessor: (row) =>
      row.collection ?? listingStorybookTranslations.common.notAvailable(),
    header: listingStorybookTranslations.columns.collection(),
    id: "collection",
    renderCell: (row) =>
      row.collection ?? listingStorybookTranslations.common.notAvailable(),
    sortValue: (row) => row.collection ?? "",
    width: 220,
  },
  {
    accessor: (row) => row.updatedAt,
    header: listingStorybookTranslations.columns.lastEdited(),
    id: "updatedAt",
    renderCell: (row) => formatStoryDate(row.updatedAt),
    sortValue: (row) => new Date(row.updatedAt),
    width: 180,
  },
];

const categoryOptions = Array.from(
  new Set(storyRows.map((row) => row.category)),
)
  .sort()
  .map((category) => ({ label: category, value: category }));

const filters: ListingFilter<AgentStoryRow>[] = [
  {
    id: "status",
    label: listingStorybookTranslations.filters.status(),
    options: [
      { label: listingStorybookTranslations.status.active(), value: "active" },
      { label: listingStorybookTranslations.status.draft(), value: "draft" },
    ],
    variant: "multi-select",
  },
  {
    id: "category",
    label: listingStorybookTranslations.filters.category(),
    options: categoryOptions,
    variant: "select",
  },
];

const baseListingProps = {
  columns,
  density: "comfortable" as const,
  filters,
  getRowId: (row: AgentStoryRow) => row.id,
  pagination: {
    hasPageInput: false,
    hasRowCountInput: false,
    pageSize: 10,
  },
  primaryAction: {
    label: listingStorybookTranslations.actions.startExpertAgent(),
    onClick: () => undefined,
  },
  search: {
    label: listingStorybookTranslations.page.searchLabel(),
  },
  rowActionMenuItems: (row: AgentStoryRow) => [
    <MenuItem key="open">
      {listingStorybookTranslations.actions.open(row.name)}
    </MenuItem>,
    <MenuItem key="edit">
      {listingStorybookTranslations.actions.editExpertAgent()}
    </MenuItem>,
    <MenuItem key="eval">
      {listingStorybookTranslations.actions.evalTesting()}
    </MenuItem>,
    <MenuItem key="play">
      {listingStorybookTranslations.actions.playWithAgent()}
    </MenuItem>,
    <MenuItem
      isDisabled
      key="deactivate"
    >
      {listingStorybookTranslations.actions.deactivateExpertAgent()}
    </MenuItem>,
  ],
  title: listingStorybookTranslations.page.title(),
};

const meta = {
  title: "Common/ListingPageTemplate",
  component: ListingPageTemplate<AgentStoryRow, AgentStoryApiData>,
  parameters: {
    docs: {
      description: {
        component: listingStorybookTranslations.docs.componentDescription(),
      },
    },
  },
} satisfies Meta<typeof ListingPageTemplate<AgentStoryRow, AgentStoryApiData>>;

export default meta;

type Story = StoryObj<typeof meta>;

export const WithData: Story = {
  args: {
    ...baseListingProps,
    description: listingStorybookTranslations.page.description(),
    source: {
      rows: storyRows,
      type: "data",
    },
  },
};

export const Empty: Story = {
  args: {
    ...baseListingProps,
    emptyState: {
      description: listingStorybookTranslations.empty.description(),
      primaryAction: {
        label: listingStorybookTranslations.actions.startExpertAgent(),
        onClick: () => undefined,
      },
      title: listingStorybookTranslations.empty.title(),
    },
    source: {
      rows: [],
      type: "data",
    },
  },
};

export const NoResults: Story = {
  args: {
    ...baseListingProps,
    filters: [
      {
        id: "status",
        label: listingStorybookTranslations.filters.status(),
        options: [
          {
            label: listingStorybookTranslations.status.archived(),
            value: "Archived",
          },
        ],
        value: "Archived",
        variant: "select",
      },
    ],
    noResultsState: {
      description: listingStorybookTranslations.noResults.description(),
      title: listingStorybookTranslations.noResults.title(),
    },
    source: {
      rows: storyRows,
      type: "data",
    },
  },
};

export const Loading: Story = {
  args: {
    ...baseListingProps,
    source: {
      selectRows: (data) => data.items,
      type: "query",
      useList: () => ({
        data: { items: [] },
        isLoading: true,
      }),
    },
  },
};

export const ErrorWithRetry: Story = {
  args: {
    ...baseListingProps,
    errorState: {
      description: listingStorybookTranslations.error.description(),
      title: listingStorybookTranslations.error.title(),
    },
    source: {
      selectRows: (data) => data.items,
      type: "query",
      useList: () => ({
        error: new Error("Request failed"),
        isError: true,
        refetch: () => undefined,
      }),
    },
  },
};

export const WithBanners: Story = {
  args: {
    ...baseListingProps,
    notice: [
      {
        severity: "success",
        text: listingStorybookTranslations.notices.success(),
      },
      {
        role: "status",
        severity: "warning",
        text: listingStorybookTranslations.notices.warning(),
      },
      {
        role: "alert",
        severity: "error",
        text: listingStorybookTranslations.notices.error(),
      },
    ],
    source: {
      rows: storyRows,
      type: "data",
    },
  },
};

export const WithTabs: Story = {
  args: {
    description: listingStorybookTranslations.page.tabDescription(),
    title: listingStorybookTranslations.page.title(),
    tabs: [
      {
        ...baseListingProps,
        id: "all",
        label: listingStorybookTranslations.tabs.allAgents(),
        notificationCount: storyRows.length,
        source: {
          rows: storyRows,
          type: "data",
        },
      },
      {
        ...baseListingProps,
        id: "drafts",
        label: listingStorybookTranslations.tabs.drafts(),
        notificationCount: storyRows.filter((row) => row.status === "draft")
          .length,
        source: {
          rows: storyRows.filter((row) => row.status === "draft"),
          type: "data",
        },
      },
    ],
  },
};

export const WithRowActions: Story = {
  args: {
    ...baseListingProps,
    rowActionMenuItems: (row) => [
      <MenuItem key="open">
        {listingStorybookTranslations.actions.open(row.name)}
      </MenuItem>,
      <MenuItem key="edit">
        {listingStorybookTranslations.actions.editExpertAgent()}
      </MenuItem>,
      <MenuItem
        isDisabled
        key="deactivate"
      >
        {listingStorybookTranslations.actions.deactivateExpertAgent()}
      </MenuItem>,
    ],
    source: {
      rows: storyRows,
      type: "data",
    },
  },
};

export const WithRowSelection: Story = {
  args: {
    ...baseListingProps,
    bulkActionMenuItems: () => [
      <MenuItem key="export">
        {listingStorybookTranslations.actions.exportSelected()}
      </MenuItem>,
      <MenuItem key="archive">
        {listingStorybookTranslations.actions.archiveSelected()}
      </MenuItem>,
    ],
    hasRowSelection: true,
    selection: {
      initialSelectedRowIds: {
        "7a9516b4-5be0-4e57-b19c-d5b0880a2847": true,
      },
    },
    source: {
      rows: storyRows,
      type: "data",
    },
  },
};
