"use client";

import { useState } from "react";
import Link from "next/link";
import {
  Box,
  Callout,
  Card,
  EmptyState,
  Heading5,
  Toast,
  ToastStack,
} from "@okta/odyssey-react-mui";
import { AddIcon } from "@okta/odyssey-react-mui/icons";

import { ListingPageTemplate } from "@/components/common/listing";
import { ResourceStatus } from "@/components/common/status";
import { SUCCESS_TOAST_AUTO_DISMISS_MS } from "@/components/common/feedback";
import type {
  DigitalCoworkerListResponse,
  DigitalCoworkerResponse,
} from "@/lib/apiClient";
import { useListDigitalCoworkersApiDigitalCoworkersGet } from "@/lib/apiClient";
import { useCapabilityContext } from "@/providers/Capability";
import { DIGITAL_COWORKER_STATUS } from "@/types/studio-status";

import { DigitalCoworkerDrawer } from "./DigitalCoworkerDrawer";
import { digitalCoworkersListStyles as styles } from "./DigitalCoworkersList.styles";
import { digitalCoworkerTranslations as t } from "./translations";

const LOADING_CARD_COUNT = 6;

export function CoworkerCard({
  coworker,
  imageUrl,
  isPreview = false,
  onEdit,
  showStatus = false,
}: {
  coworker: DigitalCoworkerResponse;
  imageUrl?: string;
  isPreview?: boolean;
  onEdit?: () => void;
  showStatus?: boolean;
}) {
  const statusTag = showStatus
    ? coworker.status === DIGITAL_COWORKER_STATUS.active
      ? {
          label: t.statusActive(),
        }
      : coworker.status === DIGITAL_COWORKER_STATUS.pending
        ? {
            label: t.statusPending(),
          }
        : {
            label: t.statusDisabled(),
          }
    : undefined;

  return (
    <Box sx={styles.card}>
      <Card
        onClick={onEdit}
        variant="stack"
      >
        <Box sx={styles.cardContent}>
          {imageUrl || coworker.has_logo ? (
            <img
              alt=""
              src={
                imageUrl ?? `/api/studio/digital-coworkers/${coworker.id}/logo`
              }
            />
          ) : null}
          <Box sx={styles.summary}>
            <Heading5>{coworker.display_name}</Heading5>
            {coworker.subtitle ? (
              <Box sx={styles.subtitle}>{coworker.subtitle}</Box>
            ) : null}
            <Box sx={styles.meta}>
              {statusTag ? (
                <ResourceStatus
                  label={statusTag.label}
                  status={coworker.status}
                />
              ) : null}
              <Box sx={styles.skillLink}>
                <Link
                  onClick={(event) => event.stopPropagation()}
                  href={`/coworker-skills?category=${encodeURIComponent(coworker.display_name)}&owner=all&status=active`}
                >
                  {isPreview
                    ? t.previewSkillCount()
                    : t.skillCount(coworker.skill_count)}
                </Link>
              </Box>
            </Box>
            {(coworker.capabilities ?? []).length > 0 ? (
              <Box
                component="ul"
                sx={styles.capabilities}
              >
                {(coworker.capabilities ?? []).map((capability) => (
                  <li key={capability}>{capability}</li>
                ))}
              </Box>
            ) : null}
          </Box>
        </Box>
      </Card>
    </Box>
  );
}

function LoadingCards() {
  return (
    <div aria-label={t.loadingLabel()}>
      <Box sx={styles.grid}>
        {Array.from({ length: LOADING_CARD_COUNT }, (_, index) => (
          <Box
            key={index}
            sx={styles.card}
          >
            <Card
              description={t.loadingCardDescription()}
              image={<span />}
              isLoading
              title={t.loadingCardTitle()}
              variant="stack"
            >
              <span />
            </Card>
          </Box>
        ))}
      </Box>
    </div>
  );
}

export function DigitalCoworkersList() {
  const { isSuperAdmin } = useCapabilityContext();
  const [selectedCoworker, setSelectedCoworker] =
    useState<DigitalCoworkerResponse | null>(null);
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const query =
    useListDigitalCoworkersApiDigitalCoworkersGet<DigitalCoworkerListResponse>({
      query: {
        select: (response) => response.data as DigitalCoworkerListResponse,
      },
    });
  const coworkers = query.data?.items ?? [];

  let content;
  if (query.isLoading) {
    content = <LoadingCards />;
  } else if (query.isError) {
    content = (
      <Box sx={styles.state}>
        <Callout
          linkText={t.errorRetry()}
          onLinkClick={() => void query.refetch()}
          role="alert"
          severity="error"
          text={t.errorDescription()}
          title={t.errorTitle()}
        />
      </Box>
    );
  } else if (coworkers.length === 0) {
    content = (
      <Box sx={styles.state}>
        <EmptyState
          description={t.emptyDescription()}
          heading={t.emptyTitle()}
        />
      </Box>
    );
  } else {
    content = (
      <Box sx={styles.grid}>
        {coworkers.map((coworker) => (
          <CoworkerCard
            coworker={coworker}
            key={coworker.id}
            showStatus={isSuperAdmin}
            onEdit={
              isSuperAdmin
                ? () => {
                    setSelectedCoworker(coworker);
                    setIsDrawerOpen(true);
                  }
                : undefined
            }
          />
        ))}
      </Box>
    );
  }

  return (
    <>
      <ListingPageTemplate<DigitalCoworkerResponse>
        content={content}
        description={t.description()}
        primaryAction={{
          isHidden: !isSuperAdmin,
          label: t.addButton(),
          onClick: () => {
            setSelectedCoworker(null);
            setIsDrawerOpen(true);
          },
          startIcon: <AddIcon />,
        }}
        title={
          query.isLoading
            ? t.loadingTitle()
            : t.title(query.data?.total ?? coworkers.length)
        }
      />
      <DigitalCoworkerDrawer
        coworker={selectedCoworker}
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        onSaved={async (message) => {
          await query.refetch();
          setToast(message);
        }}
      />
      {toast ? (
        <ToastStack>
          <Toast
            autoHideDuration={SUCCESS_TOAST_AUTO_DISMISS_MS}
            isVisible
            onHide={() => setToast(null)}
            role="status"
            severity="success"
            text={toast}
          />
        </ToastStack>
      ) : null}
    </>
  );
}
