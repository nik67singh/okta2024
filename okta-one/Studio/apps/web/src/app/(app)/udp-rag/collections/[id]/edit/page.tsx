"use client";

import { useEffect, useMemo } from "react";
import { useParams, useRouter } from "next/navigation";
import { DetailPageTemplate } from "@/components/common/detail-page";
import { PageErrorCallout } from "@/components/common/feedback";
import { useReturnTo } from "@/components/common/navigation/useReturnTo";
import { CollectionForm } from "@/features/udp-rag/components/collections/collection-form";
import { collectionTranslations as t } from "@/features/udp-rag/components/collections/translations";
import type { CollectionDraft } from "@/features/udp-rag/components/collections/types";
import { apiClient, TransitionStatus } from "@/lib/apiClient";
import {
  ownerFromEmail,
  type OwnershipUser,
} from "@/components/common/ownership/owners";

function ownersFromEmails(ownerEmails: string[]): OwnershipUser[] {
  return ownerEmails.map((email, index) =>
    ownerFromEmail(email, { isCreator: index === 0 }),
  );
}

// Only a draft collection is editable here. Every other status — active,
// pending_review, approved, rejected, etc. — is blocked outright, with no
// save path.
export default function EditCollectionPage() {
  const params = useParams<{ id: string }>();
  const collectionId = params.id;
  const query = apiClient.rag.useGetCollection({ collectionId });
  const router = useRouter();
  const { returnTo } = useReturnTo("/udp-rag", "/udp-rag?tab=collections");
  const isDraft = query.data?.status === TransitionStatus.draft;
  const isLockedStatus = Boolean(query.data) && !isDraft;

  // Only a draft is editable here (saving a non-draft would fork a new version
  // on the backend).
  useEffect(() => {
    if (isLockedStatus) router.replace(returnTo);
  }, [isLockedStatus, returnTo, router]);

  const initialData = useMemo(():
    | (CollectionDraft & {
        id: string;
      })
    | undefined => {
    if (!query.data) return undefined;

    const ownerEmails = query.data.owners?.length
      ? query.data.owners
      : query.data.created_by
        ? [query.data.created_by]
        : [];

    return {
      id: query.data.id,
      description: query.data.description ?? "",
      name: query.data.name,
      owners: ownersFromEmails(ownerEmails),
      selectedDataSourceIds: query.data.data_source_ids,
    };
  }, [query.data]);

  if (query.isLoading || isLockedStatus) {
    // The template's own loading state keeps the header and back link, like
    // the data source edit page's skeleton. Only the initial load shows it, so
    // a background refetch never swaps the form back to a skeleton. It also
    // covers the moment before the redirect for a locked collection.
    return (
      <DetailPageTemplate
        backLink={{ href: returnTo, label: t.title.backLink() }}
        isLoading
        loadingLabel={t.loading.collection()}
        title={t.title.heading(true)}
      >
        {null}
      </DetailPageTemplate>
    );
  }

  if (!query.data) {
    return (
      <PageErrorCallout
        testId="edit-collection-page-error"
        text={t.loadError.description()}
        title={t.loadError.title()}
      />
    );
  }

  return initialData ? (
    <CollectionForm
      initialData={initialData}
      mode="edit"
    />
  ) : null;
}
