"use client";

import React from "react";
import { Box, Callout } from "@okta/odyssey-react-mui";

import { useCapabilityContext } from "@/providers/Capability";
import { OdysseyAppLoadingScreen } from "@/providers/OdysseyAppProvider";
import { AccessRequiredState } from "./atoms/AccessRequiredState";
import { PAGE_POLICY } from "./pagePolicies";
import { accessTranslations, type StudioAccessPage } from "./translations";

/**
 * Page-level gate (BTGAI-3773, option B): renders the access-required state in
 * place of `children` when the caller does not meet the page's rule. `page`
 * picks both the rule and the message.
 *
 * Every page follows its studio_rbac_policy row (see PAGE_POLICY), so a tier
 * that opens e.g. skill:read to any_user shows Coworker Skills to a user with
 * no role.
 *
 * Presentation only — every API route still enforces access server-side.
 * Content is held back until the access payload has arrived, so a no-role
 * user's page never mounts and never fires its data requests.
 */
export function RequireStudioRole({
  children,
  page,
}: {
  children: React.ReactNode;
  page: StudioAccessPage;
}) {
  const { access, canUsePolicy, error, isSuperAdmin, refresh } =
    useCapabilityContext();

  // A failed access check is not "no access" — telling someone they lack a
  // role because a request failed would be wrong, so offer a retry instead.
  if (error) {
    return (
      <Box
        data-testid="studio-access-error"
        sx={{ p: 6 }}
      >
        <Callout
          linkText={accessTranslations.error.retry()}
          onLinkClick={() => void refresh()}
          role="alert"
          severity="error"
          text={accessTranslations.error.text()}
          title={accessTranslations.error.title()}
        />
      </Box>
    );
  }

  // Only the first load blocks. A later refresh (e.g. after assuming or
  // reverting a role) keeps the previous answer on screen rather than
  // unmounting the page and throwing away its state.
  if (!access) {
    return (
      <OdysseyAppLoadingScreen
        embedded
        testId="studio-access-loading"
      />
    );
  }

  const isAllowed =
    page === "admin" ? isSuperAdmin : canUsePolicy(PAGE_POLICY[page]);
  if (!isAllowed) {
    return <AccessRequiredState page={page} />;
  }

  return <>{children}</>;
}
