"use client";

import { DetailPageTemplate } from "@/components/common/detail-page";
import { usePathname } from "next/navigation";
import { detailText as t } from "@/features/eval-new/dataset-experiments/detail-utils";

export default function Loading() {
  const label = t(
    usePathname()?.endsWith("/questions")
      ? "loadingQuestions"
      : "loadingDataset",
  );
  return (
    <DetailPageTemplate
      title={t("title")}
      titleHeadingLevel={3}
      backLink={{ href: "/datasets", label: t("back") }}
      transparentHeader
      isLoading
      loadingLabel={label}
      tabsLabel={t("tabs")}
      tabs={[
        { id: "experiments", label: t("experiments"), content: null },
        { id: "questions", label: t("questions"), content: null },
      ]}
    />
  );
}
