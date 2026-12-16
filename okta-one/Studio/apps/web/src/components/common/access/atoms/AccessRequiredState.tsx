"use client";

import {
  Box,
  Button,
  Heading1,
  Heading4,
  Paragraph,
} from "@okta/odyssey-react-mui";
import { LockIcon } from "@okta/odyssey-react-mui/icons";

import { PLATFORM_TEAM_CONTACT_URL } from "../constants";
import { accessTranslations, type StudioAccessPage } from "../translations";
import { accessRequiredStyles as styles } from "./AccessRequiredState.styles";

/**
 * What a Studio page shows in place of its content for a signed-in user with
 * no Studio role (BTGAI-3773): the page's own title, and a card with a
 * page-specific message and a way to request access.
 */
export function AccessRequiredState({ page }: { page: StudioAccessPage }) {
  const copy = accessTranslations.required[page];
  return (
    <Box
      data-testid="studio-access-required"
      sx={styles.root}
    >
      <Box
        component="header"
        sx={styles.header}
      >
        <Heading1>{copy.pageTitle()}</Heading1>
        <Paragraph>{copy.pageDescription()}</Paragraph>
      </Box>

      <Box
        component="section"
        sx={styles.card}
      >
        <Box
          aria-hidden="true"
          sx={styles.lockBadge}
        >
          <LockIcon />
        </Box>
        <Heading4 component="h2">{copy.title()}</Heading4>
        <Paragraph>{copy.description()}</Paragraph>
        <Box sx={styles.action}>
          <Button
            href={PLATFORM_TEAM_CONTACT_URL}
            label={accessTranslations.contactAction()}
            variant="primary"
          />
        </Box>
      </Box>
    </Box>
  );
}
