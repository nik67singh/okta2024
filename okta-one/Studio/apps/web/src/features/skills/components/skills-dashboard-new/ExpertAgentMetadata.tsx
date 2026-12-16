"use client";

import { DismissibleCallout } from "@/components/common/feedback";
import { useEffect, useId, useRef, useState } from "react";
import MuiLink from "@mui/material/Link";
import { Box, CircularProgress } from "@okta/odyssey-react-mui";
import { apiClient, type SkillResponse } from "@/lib/apiClient";
import { CollectionSource } from "@/features/collections/unified-collection";
import { OwnerCell } from "@/components/common/ownership/OwnerCell";
import type { RagDataSourceWire } from "@/types/rag";
import { PlainTextTooltip } from "@/components/common/listing";
import { DetailsKeyValueItem } from "@/components/common/details-drawer/atoms/DetailsKeyValueItem";
import { getOwnerSummary } from "../skill-owners";
import { expertAgentsTranslations as t } from "./translations";
import { expertAgentsBrowseStyles as styles } from "./index.styles";

export function ExpertAgentDescription({ value }: { value: string }) {
  const id = useId();
  const textRef = useRef<HTMLParagraphElement>(null);
  const [expanded, setExpanded] = useState(false);
  const [overflows, setOverflows] = useState(false);

  useEffect(() => {
    const element = textRef.current;
    if (!element) return;
    const measure = () => {
      // Keep the measured node clamped; expansion uses its sibling below.
      setOverflows(element.scrollHeight > element.clientHeight + 1);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => observer.disconnect();
  }, [value]);

  return (
    <Box sx={styles.description}>
      <Box sx={styles.descriptionContainer}>
        <Box
          component="p"
          ref={textRef}
          id={expanded ? undefined : id}
          aria-hidden={expanded || undefined}
          sx={[
            styles.descriptionText,
            styles.descriptionClamp,
            ...(expanded ? [styles.descriptionMeasure] : []),
          ]}
        >
          {value}
        </Box>
        {expanded && (
          <Box
            component="p"
            id={id}
            sx={styles.descriptionText}
          >
            {value}
          </Box>
        )}
      </Box>
      {(overflows || expanded) && (
        <MuiLink
          component="button"
          type="button"
          aria-controls={id}
          aria-expanded={expanded}
          sx={styles.descriptionToggle}
          onClick={() => setExpanded((current) => !current)}
        >
          {expanded ? t.common.showLess() : t.drawer.viewMore()}
        </MuiLink>
      )}
    </Box>
  );
}

export function ExpertAgentOwners({ skill }: { skill: SkillResponse }) {
  const { ownerName, ownerNames } = getOwnerSummary(skill);
  return (
    <Box sx={styles.ownerTooltip}>
      <OwnerCell
        ownerName={ownerName}
        ownerNames={ownerNames}
      />
    </Box>
  );
}

function ExpertAgentFieldLoader({ label }: { label: string }) {
  return (
    <Box
      role="status"
      sx={styles.collectionProgress}
    >
      <CircularProgress ariaLabel={label} />
      <span>{label}</span>
    </Box>
  );
}

const VISIBLE_NAME_COUNT = 3;

export function ExpertAgentNameList({ names }: { names: string[] }) {
  if (!names.length) return <>{t.common.none()}</>;
  const visible = names.slice(0, VISIBLE_NAME_COUNT);
  const hidden = names.slice(VISIBLE_NAME_COUNT);
  return (
    <Box sx={styles.nameList}>
      <span>{visible.join(", ")}</span>
      {hidden.length > 0 && (
        <PlainTextTooltip text={hidden.join(", ")}>
          <Box
            component="span"
            sx={styles.nameListMore}
          >
            {t.common.additionalCount(hidden.length)}
          </Box>
        </PlainTextTooltip>
      )}
    </Box>
  );
}

export function ExpertAgentCollectionFields({
  skill,
}: {
  skill: SkillResponse;
}) {
  const collectionId = skill.collection_id?.trim() || "";
  const source = skill.collection_source || CollectionSource.Kendra;
  const isUdp = source === CollectionSource.UDP;
  const kendra = apiClient.collections.useList({
    enabled: Boolean(collectionId) && source === CollectionSource.Kendra,
    retry: false,
  });
  const udp = apiClient.rag.useGetCollection(
    { collectionId },
    { enabled: Boolean(collectionId) && isUdp, retry: false },
  );
  const query = isUdp ? udp : kendra;
  const kendraCollection = kendra.data?.find(
    (item) => item.id === collectionId,
  );
  const collection = isUdp ? udp.data : kendraCollection;
  const sourceIds = isUdp
    ? udp.data?.data_source_ids
    : kendraCollection && apiClient.collections.getSourceIds(kendraCollection);
  const loading =
    Boolean(collectionId) && (query.isLoading || query.isFetching);
  const invalid =
    Boolean(collectionId) &&
    (query.isError ||
      !collection ||
      !collection.name?.trim() ||
      !sourceIds ||
      ![CollectionSource.Kendra, CollectionSource.UDP].some(
        (value) => value === source,
      ));
  const udpSources = apiClient.rag.useListDataSources(
    { collection_id: collectionId, limit: 500 },
    { enabled: Boolean(collectionId) && isUdp, retry: false },
  );
  const toolNames = uniqueNames(
    (skill.tools ?? [])
      .filter((tool) => tool.tool_id)
      .map((tool) => [tool.tool_id, tool.tool_name?.trim() || tool.tool_id]),
  );
  // Skipped for invalid collections, whose details may be malformed.
  const sourceNames = invalid
    ? []
    : isUdp
      ? getUdpSourceNames(sourceIds, udpSources.data)
      : getKendraSourceNames(kendraCollection?.details);
  const sourcesLoading =
    loading || (isUdp && (udpSources.isLoading || udpSources.isFetching));
  const sourcesInvalid = invalid || (isUdp && udpSources.isError);

  return (
    <>
      <DetailsKeyValueItem
        label={t.drawer.ragCollection()}
        value={
          !collectionId ? (
            t.common.notAvailable()
          ) : loading ? (
            <ExpertAgentFieldLoader label={t.drawer.collectionLoading()} />
          ) : invalid ? (
            <DismissibleCallout
              severity="error"
              role="alert"
              text={t.drawer.collectionError()}
              linkText={t.drawer.retry()}
              onLinkClick={() => void query.refetch()}
            />
          ) : (
            collection?.name
          )
        }
      />
      <DetailsKeyValueItem
        label={t.drawer.tools()}
        value={<ExpertAgentNameList names={toolNames} />}
      />
      <DetailsKeyValueItem
        label={t.drawer.dataSources()}
        value={
          !collectionId ? (
            t.common.none()
          ) : sourcesLoading ? (
            <ExpertAgentFieldLoader label={t.drawer.dataSourcesLoading()} />
          ) : sourcesInvalid ? (
            t.common.notAvailable()
          ) : (
            <ExpertAgentNameList names={sourceNames} />
          )
        }
      />
    </>
  );
}

// Dedupes by id, in first-seen order.
function uniqueNames(entries: [string, string][]) {
  return [...new Map(entries).values()];
}

function getUdpSourceNames(ids: string[] | undefined, sources: unknown) {
  const nameById = new Map(
    (Array.isArray(sources) ? (sources as RagDataSourceWire[]) : []).map(
      (source) => [source.id, source.name?.trim()],
    ),
  );
  return uniqueNames((ids ?? []).map((id) => [id, nameById.get(id) || id]));
}

function getKendraSourceNames(
  details: { [key: string]: unknown }[] | null | undefined,
) {
  return uniqueNames(
    (details ?? []).map((detail) => {
      const id = String(detail.id);
      const name = [detail.datasource_name, detail.datasource_type].find(
        (value): value is string =>
          typeof value === "string" && Boolean(value.trim()),
      );
      return [id, name?.trim() || id];
    }),
  );
}
