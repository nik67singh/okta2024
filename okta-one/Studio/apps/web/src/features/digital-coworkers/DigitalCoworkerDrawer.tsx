"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { GlobalStyles, Modal } from "@mui/material";
import {
  Box,
  Button,
  Callout,
  Drawer,
  FileUploader,
  Heading4,
  IconWithTooltip,
  Select,
  TextField,
} from "@okta/odyssey-react-mui";

import type {
  CreateDigitalCoworkerRequest,
  DigitalCoworkerResponse,
  UpdateDigitalCoworkerRequest,
} from "@/lib/apiClient";
import {
  useCreateDigitalCoworkerApiDigitalCoworkersPost,
  useUpdateDigitalCoworkerApiDigitalCoworkersCoworkerIdPatch,
} from "@/lib/apiClient";
import { LoadingSpinner } from "@/components/ui/loading-spinner";
import {
  DIGITAL_COWORKER_STATUS,
  type DigitalCoworkerStatus,
} from "@/types/studio-status";

import { CoworkerCard } from "./DigitalCoworkersList";
import { digitalCoworkersListStyles as styles } from "./DigitalCoworkersList.styles";
import { digitalCoworkerTranslations as t } from "./translations";

type Props = {
  coworker: DigitalCoworkerResponse | null;
  isOpen: boolean;
  onClose: () => void;
  onSaved: (message: string) => Promise<void> | void;
};

type FieldWithInfoProps = {
  children: ReactNode;
  tooltipText: string;
};

function FieldWithInfo({ children, tooltipText }: FieldWithInfoProps) {
  return (
    <Box sx={styles.fieldWithInfo}>
      {children}
      <Box sx={styles.fieldInfo}>
        <IconWithTooltip
          placement="top"
          tooltipText={tooltipText}
        />
      </Box>
    </Box>
  );
}

type FormState = {
  capabilities: string;
  categoryName: string;
  displayName: string;
  displayOrder: string;
  slug: string;
  status: DigitalCoworkerStatus;
  subtitle: string;
};

const emptyForm: FormState = {
  capabilities: "",
  categoryName: "",
  displayName: "",
  displayOrder: "",
  slug: "",
  status: DIGITAL_COWORKER_STATUS.active,
  subtitle: "",
};

function formFor(coworker: DigitalCoworkerResponse | null): FormState {
  if (!coworker) return emptyForm;
  return {
    capabilities: (coworker.capabilities ?? []).join("\n"),
    categoryName: coworker.category_name,
    displayName: coworker.display_name,
    displayOrder: coworker.display_order?.toString() ?? "",
    slug: coworker.slug,
    status: coworker.status,
    subtitle: coworker.subtitle ?? "",
  };
}

function capabilitiesFrom(value: string) {
  return value
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function DigitalCoworkerDrawer({
  coworker,
  isOpen,
  onClose,
  onSaved,
}: Props) {
  const [form, setForm] = useState<FormState>(emptyForm);
  const [logo, setLogo] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const errorBannerRef = useRef<HTMLDivElement>(null);
  const create = useCreateDigitalCoworkerApiDigitalCoworkersPost();
  const update = useUpdateDigitalCoworkerApiDigitalCoworkersCoworkerIdPatch();
  const isEditing = Boolean(coworker);
  const isSaving = isSubmitting || create.isPending || update.isPending;

  useEffect(() => {
    if (!isOpen) return;
    setForm(formFor(coworker));
    setLogo(null);
    setError(null);
  }, [coworker, isOpen]);

  const logoPreview = useMemo(
    () => (logo ? URL.createObjectURL(logo) : undefined),
    [logo],
  );
  useEffect(
    () => () => {
      if (logoPreview) URL.revokeObjectURL(logoPreview);
    },
    [logoPreview],
  );

  useEffect(() => {
    if (!error) return;
    errorBannerRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "start",
    });
  }, [error]);

  const capabilities = capabilitiesFrom(form.capabilities);
  const fieldError =
    capabilities.length > 5 ? t.formCapabilitiesLimit() : undefined;
  const canSave =
    form.displayName.trim().length > 0 &&
    form.slug.trim().length > 0 &&
    (isEditing || form.categoryName.trim().length > 0) &&
    !fieldError &&
    !isSaving;
  const drawerAriaLabel = isEditing ? t.editTitle() : t.addTitle();

  const preview: DigitalCoworkerResponse = {
    capabilities,
    category_name: form.categoryName || t.formCategoryPlaceholder(),
    created_at: coworker?.created_at ?? new Date(0).toISOString(),
    display_name: form.displayName || t.previewName(),
    display_order:
      form.displayOrder === "" ? null : Number(form.displayOrder) || 0,
    has_logo: Boolean(logoPreview || coworker?.has_logo),
    id: coworker?.id ?? "preview",
    skill_count: coworker?.skill_count ?? 0,
    slug: form.slug || "preview",
    status: form.status,
    subtitle: form.subtitle || null,
    updated_at: coworker?.updated_at ?? new Date(0).toISOString(),
  };

  const set = (key: keyof FormState, value: string) =>
    setForm((current) => ({ ...current, [key]: value }));

  const save = async () => {
    if (!canSave) return;
    setIsSubmitting(true);
    setError(null);
    try {
      const logoSvg = logo ? await logo.text() : undefined;
      const common = {
        capabilities,
        display_name: form.displayName.trim(),
        display_order:
          form.displayOrder === "" ? null : Number(form.displayOrder),
        slug: form.slug.trim(),
        status: form.status,
        subtitle: form.subtitle.trim() || null,
        logo_svg: logoSvg,
      };
      let savedCoworker: DigitalCoworkerResponse;
      if (coworker) {
        const response = await update.mutateAsync({
          coworkerId: coworker.id,
          data: common satisfies UpdateDigitalCoworkerRequest,
        });
        if (response.status !== 200) throw new Error(t.saveError());
        savedCoworker = response.data;
      } else {
        const response = await create.mutateAsync({
          data: {
            ...common,
            category_name: form.categoryName.trim(),
          } satisfies CreateDigitalCoworkerRequest,
        });
        if (response.status !== 201) throw new Error(t.saveError());
        savedCoworker = response.data;
      }
      await onSaved(
        coworker
          ? t.updated(savedCoworker.display_name)
          : t.created(savedCoworker.display_name),
      );
      onClose();
    } catch (caughtError) {
      setError(
        caughtError instanceof Error ? caughtError.message : t.saveError(),
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <>
      <GlobalStyles
        styles={{
          '[data-se="digital-coworker-drawer"] .MuiDrawer-paper': {
            inlineSize: "min(44rem, 100vw) !important",
            maxInlineSize: "100vw !important",
            maxWidth: "100vw !important",
            width: "min(44rem, 100vw) !important",
          },
        }}
      />
      <Drawer
        ariaLabel={drawerAriaLabel}
        hasDividers
        isOpen={isOpen}
        onClose={onClose}
        testId="digital-coworker-drawer"
        title={isEditing ? t.editTitle() : t.addTitle()}
        primaryCallToActionComponent={
          <Button
            isDisabled={!canSave}
            label={isSaving ? t.saving() : t.save()}
            onClick={() => void save()}
            variant="primary"
          />
        }
        secondaryCallToActionComponent={
          <Button
            isDisabled={isSaving}
            label={t.cancel()}
            onClick={onClose}
            variant="secondary"
          />
        }
      >
        <Box sx={styles.drawerContent}>
          {error ? (
            <div ref={errorBannerRef}>
              <Callout
                role="alert"
                severity="error"
                text={error}
                title={t.saveErrorTitle()}
              />
            </div>
          ) : null}
          <Box sx={styles.formGrid}>
            <FieldWithInfo tooltipText={t.formDisplayNameTooltip()}>
              <TextField
                hasInitialFocus
                isFullWidth
                label={t.formDisplayName()}
                onChange={(event) => set("displayName", event.target.value)}
                placeholder={t.formDisplayNamePlaceholder()}
                value={form.displayName}
              />
            </FieldWithInfo>
            <FieldWithInfo tooltipText={t.formCategoryNameTooltip()}>
              <TextField
                isDisabled={isEditing}
                isFullWidth
                label={t.formCategoryName()}
                onChange={(event) => set("categoryName", event.target.value)}
                placeholder={t.formCategoryNamePlaceholder()}
                value={form.categoryName}
              />
            </FieldWithInfo>
            <FieldWithInfo tooltipText={t.formSlugTooltip()}>
              <TextField
                isFullWidth
                label={t.formSlug()}
                onChange={(event) => set("slug", event.target.value)}
                placeholder={t.formSlugPlaceholder()}
                value={form.slug}
              />
            </FieldWithInfo>
            <FieldWithInfo tooltipText={t.formSubtitleTooltip()}>
              <TextField
                isFullWidth
                isOptional
                label={t.formSubtitle()}
                onChange={(event) => set("subtitle", event.target.value)}
                placeholder={t.formSubtitlePlaceholder()}
                value={form.subtitle}
              />
            </FieldWithInfo>
            <FieldWithInfo tooltipText={t.formCapabilitiesTooltip()}>
              <TextField
                errorMessage={fieldError}
                hint={t.formCapabilitiesHint()}
                isFullWidth
                isMultiline
                isOptional
                label={t.formCapabilities()}
                onChange={(event) => set("capabilities", event.target.value)}
                placeholder={t.formCapabilitiesPlaceholder()}
                value={form.capabilities}
              />
            </FieldWithInfo>
            <FieldWithInfo tooltipText={t.formDisplayOrderTooltip()}>
              <TextField
                isFullWidth
                isOptional
                label={t.formDisplayOrder()}
                min={0}
                onChange={(event) => set("displayOrder", event.target.value)}
                placeholder={t.formDisplayOrderPlaceholder()}
                type="number"
                value={form.displayOrder}
              />
            </FieldWithInfo>
            <FieldWithInfo tooltipText={t.formStatusTooltip()}>
              <Select
                isFullWidth
                label={t.formStatus()}
                onChange={(event) =>
                  set("status", event.target.value as FormState["status"])
                }
                options={[
                  {
                    text: t.statusActive(),
                    value: DIGITAL_COWORKER_STATUS.active,
                  },
                  {
                    text: t.statusPending(),
                    value: DIGITAL_COWORKER_STATUS.pending,
                  },
                  {
                    text: t.statusDisabled(),
                    value: DIGITAL_COWORKER_STATUS.inactive,
                  },
                ]}
                value={form.status}
              />
            </FieldWithInfo>
            <FieldWithInfo tooltipText={t.formLogoTooltip()}>
              <FileUploader
                acceptedFileTypes={[".svg", "image/svg+xml"]}
                hint={t.formLogoHint()}
                isDisabled={isSaving}
                isFullWidth
                isOptional
                label={t.formLogo()}
                onChange={(files) => setLogo(files[0] ?? null)}
                type="single"
                value={logo ? [logo] : []}
                variant="button"
              />
            </FieldWithInfo>
          </Box>
          <Box sx={styles.previewSection}>
            <Heading4>{t.previewTitle()}</Heading4>
            <Box sx={styles.previewCanvas}>
              <CoworkerCard
                coworker={preview}
                imageUrl={logoPreview}
                isPreview
                showStatus
              />
            </Box>
          </Box>
        </Box>
      </Drawer>
      <Modal
        disableEscapeKeyDown
        disableRestoreFocus
        hideBackdrop
        open={isSaving}
        sx={styles.pageLoader}
      >
        <div tabIndex={-1}>
          <LoadingSpinner label={t.saving()} />
        </div>
      </Modal>
    </>
  );
}
