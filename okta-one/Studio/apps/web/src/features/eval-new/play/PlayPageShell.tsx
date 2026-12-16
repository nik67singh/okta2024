"use client";

import { useRef, useState } from "react";
import { Spacing4 } from "@okta/odyssey-design-tokens";
import { Box } from "@okta/odyssey-react-mui";

import { ListingPageTemplate } from "@/components/common/listing";
import { Toaster } from "@/components/ui/sonner";
import {
  ConnectOktaResources,
  type ConnectOktaResourcesHandle,
  type Status as OktaOneConnectionStatus,
} from "@/features/connections/components/connect-okta-resources";
import { translate } from "@/locales/translator";
import { PlayWithAgents } from "./PlayWithAgents";

export function PlayPageShell() {
  const [connectionStatus, setConnectionStatus] =
    useState<OktaOneConnectionStatus>("unknown");
  const connectionControlRef = useRef<ConnectOktaResourcesHandle>(null);

  return (
    <>
      <Toaster />
      <ListingPageTemplate<never>
        title={translate("studio.evalNew.chatTitle")}
        description={translate("studio.evalNew.description")}
        headerAction={
          <ConnectOktaResources
            connectActionLabel={translate(
              "studio.evalNew.playConnection.connectAction",
            )}
            ref={connectionControlRef}
            onStatusChange={setConnectionStatus}
          />
        }
        isDescriptionNoWrap
        isFullWidth
        content={
          <Box
            sx={{
              boxSizing: "border-box",
              height: "calc(100dvh - 11rem)",
              minHeight: "24rem",
              paddingTop: Spacing4,
            }}
          >
            <PlayWithAgents
              connection={{
                controlRef: connectionControlRef,
                status: connectionStatus,
              }}
            />
          </Box>
        }
      />
    </>
  );
}
