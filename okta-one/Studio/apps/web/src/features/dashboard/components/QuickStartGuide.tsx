"use client";

import { Box, Button, Heading2, Overline } from "@okta/odyssey-react-mui";

import { dashboardTranslations as t } from "../translations";
import {
  QuickStartIllustration,
  QuickStartSection,
  QuickStartSparkle,
  quickStartGuideStyles as styles,
} from "./QuickStartGuide.styles";

const QUICK_START_GUIDE_URL =
  "https://oktainc.atlassian.net/wiki/spaces/tdieng/pages/1068663947/Okta+One+Studio+Quick+Start+Guide";

export function QuickStartGuide() {
  return (
    <QuickStartSection aria-label={t.quickStartGuide.label()}>
      <Box sx={styles.content}>
        <Overline>{t.quickStartGuide.label()}</Overline>
        <Heading2>
          <Box
            component="span"
            sx={styles.headingLine}
          >
            {t.quickStartGuide.headingLineOne()}
          </Box>
          <Box
            component="span"
            sx={styles.headingLine}
          >
            {t.quickStartGuide.headingLineTwo()}
          </Box>
        </Heading2>
        <Box sx={styles.actions}>
          <Button
            label={t.quickStartGuide.action()}
            onClick={() =>
              window.open(
                QUICK_START_GUIDE_URL,
                "_blank",
                "noopener,noreferrer",
              )
            }
            variant="secondary"
          />
        </Box>
      </Box>
      <Box sx={styles.illustration}>
        <QuickStartSparkle
          aria-hidden
          data-sparkle="left"
        />
        <QuickStartSparkle
          aria-hidden
          data-sparkle="top-right"
        />
        <QuickStartSparkle
          aria-hidden
          data-sparkle="bottom-right"
        />
        <QuickStartIllustration
          alt=""
          src="/images/figma/coworker-icon.svg"
        />
      </Box>
    </QuickStartSection>
  );
}
