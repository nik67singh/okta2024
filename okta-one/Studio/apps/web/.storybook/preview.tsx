import "../src/app/globals.css";
import type { Preview } from "@storybook/nextjs";
import { OdysseyProvider } from "@okta/odyssey-react-mui";

import { translationOverrides } from "../src/locales";
import { mswLoader } from "msw-storybook-addon/csf3";
import { setupWorker } from "msw/browser";
import { http, HttpResponse, passthrough } from "msw";
import { handlers } from "./handlers";
import { StudioProviders } from "./StudioProviders";

let mockWorker: ReturnType<typeof setupWorker>;

const preview: Preview = {
  loaders: [
    async (context) => {
      await mswLoader(async () => {
        // Initial handlers run after story overrides and survive resetHandlers.
        // Return a network error explicitly: logging an unhandled request alone
        // does not guarantee that the service worker prevents a real request.
        const worker = setupWorker(
          http.all(
            () => true,
            ({ request }) => {
              const url = new URL(request.url);
              if (
                url.pathname.startsWith("/api/") ||
                url.origin !== location.origin
              ) {
                console.error(
                  `[Storybook] Blocked unmocked request: ${request.method} ${url.pathname}`,
                );
                return HttpResponse.error();
              }
              return passthrough();
            },
          ),
        );
        await worker.start({
          quiet: true,
          onUnhandledRequest(request, print) {
            const url = new URL(request.url);
            if (
              url.pathname.startsWith("/api/") ||
              url.origin !== window.location.origin
            )
              print.error();
          },
        });
        mockWorker = worker;
        return worker;
      })(context);
      mockWorker.restoreHandlers();
    },
  ],
  beforeEach: (context) => {
    sessionStorage.removeItem("oap:skill-prefill");
    localStorage.removeItem("studio.eval.activeEvalId");
    sessionStorage.removeItem("__uiShell-sideNav-isCollapsed");
    if (context.parameters.collapsed)
      sessionStorage.setItem("__uiShell-sideNav-isCollapsed", "true");
    return () => {
      sessionStorage.removeItem("oap:skill-prefill");
      localStorage.removeItem("studio.eval.activeEvalId");
      sessionStorage.removeItem("__uiShell-sideNav-isCollapsed");
    };
  },
  decorators: [
    (Story, context) => (
      <OdysseyProvider
        hasCssBaseline
        hasScopedCssBaseline={false}
        languageCode="en"
        translationOverrides={translationOverrides}
      >
        <StudioProviders key={context.id}>
          <Story />
        </StudioProviders>
      </OdysseyProvider>
    ),
  ],
  parameters: {
    nextjs: { appDirectory: true },
    msw: { handlers },
    a11y: {
      test: "todo",
    },
    controls: {
      matchers: {
        color: /(background|color)$/i,
        date: /Date$/i,
      },
    },
    layout: "fullscreen",
  },
};

export default preview;
