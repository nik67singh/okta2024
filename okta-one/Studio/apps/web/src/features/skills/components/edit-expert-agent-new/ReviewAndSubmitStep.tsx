import { Box, Paragraph } from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import type { UnifiedCollectionOption } from "@/features/collections/unified-collection";
import {
  apiClient,
  type SkillResponse,
  type UtteranceResponse,
} from "@/lib/apiClient";
import type { ExpertAgentDraft } from "../create-expert-agent-new/types";
import { reviewAndSubmitStepStyles as styles } from "./index.styles";
import { editExpertAgentNewTranslations as t } from "./translations";
import type { UtteranceCollisionMatches } from "./collision-matches";
import { ReviewUtterances } from "./ReviewUtterances";
import { ReviewSectionHeading } from "./ReviewSectionHeading";

type ReviewAndSubmitStepProps = {
  context: WorkflowStepContext<ExpertAgentDraft>;
  skill: SkillResponse;
  collections: readonly UnifiedCollectionOption[];
  collisionMatches: UtteranceCollisionMatches;
  hasCheckedCollisions: boolean;
  persistedUtterances?: readonly UtteranceResponse[];
  isChecking?: boolean;
};

function valueOrDash(value?: string | null) {
  const trimmed = value?.trim();
  return trimmed ? trimmed : "-";
}

function DefinitionList({
  rows,
}: {
  rows: Array<[label: string, value: React.ReactNode]>;
}) {
  return (
    <Box
      component="dl"
      sx={styles.definitionList}
    >
      {rows.map(([label, value]) => (
        <Box
          component="div"
          key={label}
          sx={styles.definitionRow}
        >
          <Box
            component="dt"
            sx={styles.definitionTerm}
          >
            {label}
          </Box>
          <Box
            component="dd"
            sx={styles.definitionDescription}
          >
            {value}
          </Box>
        </Box>
      ))}
    </Box>
  );
}

export function ReviewAndSubmitStep({
  context,
  skill,
  collections,
  collisionMatches,
  hasCheckedCollisions,
  persistedUtterances,
  isChecking,
}: ReviewAndSubmitStepProps) {
  const toolsQuery = apiClient.tools.useList();
  const categoriesQuery = apiClient.skills.useListCategories({
    staleTime: 5 * 60 * 1000,
  });
  const selectedTools = (toolsQuery.data ?? []).filter((tool) =>
    context.data.selectedToolIds.includes(tool.id),
  );
  const selectedCollection = collections.find(
    (collection) => collection.id === context.data.selectedCollectionId,
  );
  const selectedCategory = (categoriesQuery.data ?? []).find(
    (category) => category.category_id === context.data.categoryId,
  );

  return (
    <Box
      data-testid="edit-expert-agent-review-step"
      sx={styles.root}
    >
      <Box
        data-testid="edit-review-details-section"
        sx={styles.section}
      >
        <ReviewSectionHeading
          title={t.review.details()}
          editLabel={t.review.editDetails()}
          onEdit={() => context.goToStep("profile")}
        />
        <DefinitionList
          rows={[
            [t.review.name(), valueOrDash(context.data.skillName)],
            [t.review.description(), valueOrDash(context.data.description)],
            [
              t.review.category(),
              valueOrDash(
                selectedCategory?.display_name ??
                  selectedCategory?.category_name ??
                  skill.category_display_name ??
                  skill.category_name,
              ),
            ],
            [
              t.review.systemInstruction(),
              valueOrDash(context.data.systemInstruction),
            ],
          ]}
        />
      </Box>

      <Box sx={styles.divider} />

      <section aria-label={t.utterances.title(context.data.utterances.length)}>
        <ReviewUtterances
          context={context}
          collisionMatches={collisionMatches}
          hasCheckedCollisions={hasCheckedCollisions}
          persistedUtterances={persistedUtterances}
          localUtteranceMetadata={context.data.localUtteranceMetadata}
          isChecking={isChecking}
        />
      </section>

      <Box sx={styles.divider} />

      <Box
        data-testid="edit-review-tools-section"
        sx={styles.section}
      >
        <ReviewSectionHeading
          title={t.review.mcpTools()}
          editLabel={t.review.editMcpTools()}
          onEdit={() => context.goToStep("mcp-tools")}
        />
        <DefinitionList
          rows={[
            [
              t.review.tools(),
              selectedTools.length
                ? selectedTools.map((tool) => tool.name).join(", ")
                : t.review.noTools(),
            ],
          ]}
        />
      </Box>

      <Box sx={styles.divider} />

      <Box
        data-testid="edit-review-collections-section"
        sx={styles.section}
      >
        <ReviewSectionHeading
          title={t.review.dataCollections()}
          editLabel={t.review.editDataCollections()}
          onEdit={() => context.goToStep("data-collections")}
        />
        <DefinitionList
          rows={[
            [t.review.collection(), valueOrDash(selectedCollection?.name)],
          ]}
        />
      </Box>

      <Box sx={styles.divider} />

      <Box
        data-testid="edit-review-ownership-section"
        sx={styles.section}
      >
        <ReviewSectionHeading
          title={t.review.ownership()}
          editLabel={t.review.editOwnership()}
          onEdit={() => context.goToStep("ownership")}
        />
        {context.data.owners.length ? (
          <Box
            component="ul"
            sx={styles.compactList}
          >
            {context.data.owners.map((owner) => (
              <Box
                component="li"
                key={owner.id}
              >
                {owner.email}
                {owner.isCreator ? t.review.primaryOwner() : ""}
              </Box>
            ))}
          </Box>
        ) : (
          <Paragraph>-</Paragraph>
        )}
      </Box>
    </Box>
  );
}
