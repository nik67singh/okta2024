import { translate } from "@/locales/translator";

export const legacySkillsDashboardTranslations = {
  readyBannerCount: (count: number) =>
    translate("studio.expertAgents.legacyDashboard.readyBannerCount", {
      count,
    }),
  readyBannerDetail: () =>
    translate("studio.expertAgents.legacyDashboard.readyBannerDetail"),
  statusFilterAll: (count: number) =>
    translate("studio.expertAgents.legacyDashboard.statusFilterAll", {
      count,
    }),
  statusFilterDraft: (count: number) =>
    translate("studio.expertAgents.legacyDashboard.statusFilterDraft", {
      count,
    }),
  statusFilterPending: (count: number) =>
    translate("studio.expertAgents.legacyDashboard.statusFilterPending", {
      count,
    }),
  statusFilterReady: (count: number) =>
    translate("studio.expertAgents.legacyDashboard.statusFilterReady", {
      count,
    }),
};
