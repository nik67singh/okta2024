import { translate } from "@/locales/translator";

const key = (name: string) => `studio.dashboard.quickActions.${name}`;
const statusKey = (name: string) => `studio.dashboard.myStatus.${name}`;
const quickStartKey = (name: string) =>
  `studio.dashboard.quickStartGuide.${name}`;

export const dashboardTranslations = {
  createDataSourceDescription: () =>
    translate(key("createDataSource.description")),
  createDataSourceTitle: () => translate(key("createDataSource.title")),
  createSkillDescription: () => translate(key("createSkill.description")),
  createSkillTitle: () => translate(key("createSkill.title")),
  heading: () => translate(key("heading")),
  manageCollectionsDescription: () =>
    translate(key("manageCollections.description")),
  manageCollectionsTitle: () => translate(key("manageCollections.title")),
  testSkillDescription: () => translate(key("testSkill.description")),
  testSkillTitle: () => translate(key("testSkill.title")),
  myStatus: {
    error: () => translate(statusKey("error")),
    heading: () => translate(statusKey("heading")),
    retry: () => translate(statusKey("retry")),
  },
  quickStartGuide: {
    action: () => translate(quickStartKey("action")),
    headingLineOne: () => translate(quickStartKey("headingLineOne")),
    headingLineTwo: () => translate(quickStartKey("headingLineTwo")),
    label: () => translate(quickStartKey("label")),
  },
} as const;
