import { translate } from "@/locales/translator";

export const appRouteTranslations = {
  loading: {
    dashboard: () => translate("studio.app.loading.dashboard"),
    datasets: () => translate("studio.app.loading.datasets"),
    expertAgents: () => translate("studio.app.loading.expertAgents"),
    generic: () => translate("studio.app.loading.generic"),
    mcpServers: () => translate("studio.app.loading.mcpServers"),
    observability: () => translate("studio.app.loading.observability"),
    play: () => translate("studio.app.loading.play"),
    udpRag: () => translate("studio.app.loading.udpRag"),
  },
} as const;
