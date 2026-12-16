import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type FormEvent,
  type MouseEvent,
} from "react";
import {
  Box,
  Drawer,
  Form,
  Link,
  Paragraph,
  Typography,
  Subordinate,
  Select,
} from "@okta/odyssey-react-mui";
import type { WorkflowStepContext } from "@/components/common/workflow-stepper";
import { normalizeUIConfig } from "@/lib/form-serializers";
import type {
  DynamicFormMetadataItem,
  DynamicFormSchema,
} from "@/types/dynamic-forms";
import type { SourceTypeOption, WizardData } from "../types";
import type { DataSourceFieldErrors } from "../validation";
import { dataSourceEditorTranslations as t } from "../translations";
import {
  buildConnectorDefaultConfig,
  mergeMissingConnectorDefaults,
} from "./source-system-config";
import { ConnectorFields } from "./connector-fields";
import { ChipListInput } from "@/components/common/chip-list-input/ChipListInput";
import { dataSourceStepStyles as styles } from "./data-source-steps.styles";
import { LoadingSkeleton } from "@/components/common/feedback";

// Step 2 chooses the connector and captures what it needs to pull data: the
// connector's own fields (served by ui_config), plus exclusion filters. The
// connector schema is reported up so step validation checks the one on screen.
export function StepSourceSystem({
  context,
  errors,
  onClearError,
  sourceTypes,
  sourceTypesPending,
  onSchemaChange,
}: {
  context: WorkflowStepContext<WizardData>;
  errors: DataSourceFieldErrors;
  onClearError: (field: keyof DataSourceFieldErrors) => void;
  sourceTypes: SourceTypeOption[];
  // An empty list is only "no connectors" once the connector query has settled.
  sourceTypesPending: boolean;
  onSchemaChange: (
    schema: { sourceType: string; schema: DynamicFormSchema } | undefined,
  ) => void;
}) {
  const { data, updateData } = context;
  const selectedSource = sourceTypes.find((s) => s.value === data.sourceType);
  // The connector list already carries each source's ui_config, so the schema is
  // built from the selected entry rather than fetched again per source.
  const dynamicSchema = useMemo(
    () =>
      selectedSource
        ? normalizeUIConfig({
            fields: selectedSource.fields,
            metadata: selectedSource.uiConfig?.metadata ?? [],
            validation: selectedSource.uiConfig?.validation,
          } as Parameters<typeof normalizeUIConfig>[0])
        : undefined,
    [selectedSource],
  );
  const [isDetailsOpen, setIsDetailsOpen] = useState(false);

  useEffect(() => {
    onSchemaChange(
      dynamicSchema && data.sourceType
        ? { sourceType: data.sourceType, schema: dynamicSchema }
        : undefined,
    );
  }, [data.sourceType, dynamicSchema, onSchemaChange]);

  // Fill connector defaults for keys the saved config doesn't have yet.
  useEffect(() => {
    if (!dynamicSchema?.fields?.length) return;
    const mergedConfig = mergeMissingConnectorDefaults(
      dynamicSchema.fields,
      data.sourceConfig,
    );
    if (mergedConfig) updateData({ sourceConfig: mergedConfig });
  }, [data.sourceConfig, dynamicSchema, updateData]);

  const sourceOptions = useMemo(
    () => [
      { text: t.source.typePlaceholder(), value: "" },
      ...sourceTypes.map((src) => ({ text: src.label, value: src.value })),
    ],
    [sourceTypes],
  );

  const handleSourceChange = useCallback(
    (value: string) => {
      if (value === data.sourceType) return;
      onClearError("sourceType");
      // Connector-specific defaults start fresh so keys don't leak across
      // connector types (e.g. two connectors can both have a baseUrl).
      const meta = sourceTypes.find((s) => s.value === value);
      updateData({
        sourceType: value,
        dbDataSourceType: value,
        sourceConfig: buildConnectorDefaultConfig(meta?.fields ?? []),
      });
    },
    [data.sourceType, onClearError, sourceTypes, updateData],
  );

  // The Details link has no destination of its own; it opens the drawer.
  const handleDetailsClick = useCallback(
    (event: MouseEvent<HTMLAnchorElement>) => {
      event.preventDefault();
      setIsDetailsOpen(true);
    },
    [],
  );

  const handleFormSubmit = useCallback((event: FormEvent<HTMLFormElement>) => {
    // Next and the footer actions own navigation; a native submit would reload.
    event.preventDefault();
  }, []);

  return (
    <Form
      isFullWidth
      name="data-source-source-system"
      noValidate
      onSubmit={handleFormSubmit}
    >
      <Box sx={styles.sourceStack}>
        {sourceTypesPending ? (
          <LoadingSkeleton label={t.source.loadingSystems()} />
        ) : sourceTypes.length === 0 ? (
          <Paragraph>{t.source.noSystems()}</Paragraph>
        ) : (
          <Select
            errorMessage={errors.sourceType}
            isFullWidth
            label={t.source.typeLabel()}
            onChange={(event) =>
              handleSourceChange(event.target.value as string)
            }
            options={sourceOptions}
            value={data.sourceType}
          />
        )}

        {selectedSource && (
          <Box sx={styles.connectorBlock}>
            <Box sx={styles.connectorHeader}>
              <Box sx={styles.inlineAction}>
                <Box sx={styles.connectorTitle}>
                  <Typography variant="body">
                    {t.source.configurationTitle(selectedSource.label)}
                  </Typography>
                </Box>
                <Link
                  href="#"
                  onClick={handleDetailsClick}
                >
                  {t.source.detailsLink()}
                </Link>
              </Box>
              <Subordinate>
                {t.source.connectorHint(selectedSource.label)}
              </Subordinate>
            </Box>

            {dynamicSchema && (
              <ConnectorFields
                atLeastOneKeys={
                  selectedSource.uiConfig?.validation?.at_least_one
                }
                atLeastOneMessage={selectedSource.uiConfig?.validation?.message}
                errors={errors.sourceConfig}
                fields={dynamicSchema.fields}
                formData={data.sourceConfig}
                onChange={(key, value) => {
                  context.clearStepError();
                  onClearError("sourceConfig");
                  updateData({
                    sourceConfig: { ...data.sourceConfig, [key]: value },
                  });
                }}
              />
            )}

            <ChipListInput
              addLabel={t.source.addItem()}
              uploadLabel={t.source.uploadCsv()}
              allowCsvUpload={false}
              hint={t.source.exclusionHint()}
              items={data.exclusionFilters}
              isOptional
              label={t.source.exclusionLabel()}
              onChange={(exclusionFilters) => {
                context.clearStepError();
                updateData({ exclusionFilters });
              }}
              placeholder={t.source.exclusionPlaceholder()}
            />
          </Box>
        )}
      </Box>

      <Drawer
        hasDividers={false}
        isOpen={isDetailsOpen}
        onClose={() => setIsDetailsOpen(false)}
        title={
          selectedSource
            ? t.source.detailsTitle(selectedSource.label)
            : t.source.detailsLink()
        }
      >
        <ConnectorInformation metadata={dynamicSchema?.metadata ?? []} />
      </Drawer>
    </Form>
  );
}

// Connector facts shown in the Details drawer: each row is a label over its
// value, with the connector's description underneath when it has one.
function ConnectorInformation({
  metadata,
}: {
  metadata: DynamicFormMetadataItem[];
}) {
  return (
    <Box sx={styles.section}>
      {metadata.map((item) => (
        <Box
          key={item.key}
          sx={styles.sectionItem}
        >
          <Box sx={styles.connectorTitle}>
            <Typography variant="body">{item.label}</Typography>
          </Box>
          <Typography variant="body">
            {item.value?.trim() ? item.value : t.source.notConfigured()}
          </Typography>
          {item.description ? (
            <Subordinate>{item.description}</Subordinate>
          ) : null}
        </Box>
      ))}
    </Box>
  );
}
