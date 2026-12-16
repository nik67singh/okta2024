"use client";

import { useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { signIn } from "next-auth/react";
import { Box, Button, Paragraph } from "@okta/odyssey-react-mui";

import { toSafeNavigationUrl } from "@/lib/safe-navigation-url";
import { useAuthContext } from "@/providers/Auth";
import {
  SigninBrandImage,
  SigninIllustration,
  signinStyles as styles,
} from "./Signin.styles";
import { getSigninConnectUrl } from "./signin-callback-url";

function safeCallbackUrl(returnTo: string | null) {
  const safeUrl = toSafeNavigationUrl(returnTo, { allowRootRelative: true });
  return safeUrl?.startsWith("/") ? safeUrl : "/";
}

export default function SigninInterface() {
  const { isAuthenticated } = useAuthContext();
  const router = useRouter();
  const searchParams = useSearchParams();
  const callbackUrl = safeCallbackUrl(searchParams.get("returnTo"));
  // A fresh sign-in also runs the Okta One agent login before landing on
  // callbackUrl; an existing session just goes there.
  const signinCallbackUrl = getSigninConnectUrl(callbackUrl);

  useEffect(() => {
    if (isAuthenticated) {
      router.push(callbackUrl);
    }
  }, [callbackUrl, isAuthenticated, router]);

  return (
    <Box
      component="section"
      sx={styles.page}
    >
      <Box sx={styles.brand}>
        <SigninBrandImage
          alt="Okta One Studio"
          src="/images/signin/okta-one-studio-login-header.svg"
        />
        <Paragraph>Your digital co-workers, all in one place</Paragraph>
      </Box>

      <SigninIllustration
        alt=""
        src="/images/signin/okta-one-login.svg?v=20261021-3"
      />

      <Box sx={styles.action}>
        <Button
          isFullWidth
          label="Continue with Okta"
          onClick={() => signIn("okta", { callbackUrl: signinCallbackUrl })}
          variant="secondary"
        />
      </Box>
    </Box>
  );
}
