"use client";

import dynamic from "next/dynamic";
import type { ReactNode } from "react";
import type { OdysseyProviderProps } from "@okta/odyssey-react-mui";

import { translationOverrides } from "@/locales";
import styles from "./OdysseyAppProvider.module.css";
import { providerTranslations } from "./translations";

const formControlIconPlaceholder = (
  <span
    aria-hidden="true"
    hidden
  />
);

const themeOverride = {
  components: {
    MuiCheckbox: {
      defaultProps: {
        icon: formControlIconPlaceholder,
      },
    },
    MuiMenu: {
      styleOverrides: {
        paper: {
          minWidth: "12rem",
        },
      },
    },
    MuiRadio: {
      defaultProps: {
        checkedIcon: formControlIconPlaceholder,
        icon: formControlIconPlaceholder,
      },
    },
  },
};

export function OdysseyAppLoadingScreen({
  embedded = false,
  testId,
}: {
  embedded?: boolean;
  testId?: string;
} = {}) {
  return (
    <div
      aria-label={providerTranslations.loading.appLabel()}
      aria-live="polite"
      className={`${styles.loadingScreen} ${embedded ? styles.embeddedLoadingScreen : ""}`}
      data-testid={testId}
      role="status"
    >
      <div className={styles.loadingContent}>
        <span
          aria-hidden="true"
          className={styles.loadingLogoStage}
        >
          <img
            alt=""
            className={styles.loadingLogo}
            height={56}
            src="/images/studio-logo.svg"
            width={56}
          />
          <span className={styles.loadingShadow} />
        </span>
        <span className={styles.loadingText}>
          {providerTranslations.loading.appText()}
        </span>
      </div>
    </div>
  );
}

const OdysseyProvider = dynamic<OdysseyProviderProps<"en">>(
  () =>
    import("@okta/odyssey-react-mui").then((mod) => ({
      default: mod.OdysseyProvider,
    })),
  {
    ssr: false,
    loading: () => <OdysseyAppLoadingScreen />,
  },
);

type OdysseyAppProviderProps = {
  children: ReactNode;
};

export default function OdysseyAppProvider({
  children,
}: OdysseyAppProviderProps) {
  return (
    <OdysseyProvider
      languageCode="en"
      translationOverrides={translationOverrides}
      hasCssBaseline
      hasScopedCssBaseline={false}
      themeOverride={themeOverride}
    >
      {children}
    </OdysseyProvider>
  );
}
