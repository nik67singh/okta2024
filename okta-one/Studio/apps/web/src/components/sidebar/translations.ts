import { AssumedRole } from "@/lib/capabilities";
import { translate } from "@/locales/translator";

export const sidebarTranslationKeys = {
  account: {
    defaultDisplayName: "studio.sidebar.account.defaultDisplayName",
    defaultUserName: "studio.sidebar.account.defaultUserName",
    menuAriaLabel: "studio.sidebar.account.menuAriaLabel",
    builder: "studio.sidebar.account.builder",
    owner: "studio.sidebar.account.owner",
    reviewer: "studio.sidebar.account.reviewer",
    superAdmin: "studio.sidebar.account.superAdmin",
    actingAs: "studio.sidebar.account.actingAs",
    assumeRoleAction: "studio.sidebar.account.assumeRoleAction",
    assumingRole: "studio.sidebar.account.assumingRole",
    assumeRoleError: "studio.sidebar.account.assumeRoleError",
    assumeRoleLabel: "studio.sidebar.account.assumeRoleLabel",
    assumeRoleMenuItem: "studio.sidebar.account.assumeRoleMenuItem",
    assumeRoleSuccess: "studio.sidebar.account.assumeRoleSuccess",
    assumeRoleTitle: "studio.sidebar.account.assumeRoleTitle",
    cancel: "studio.sidebar.account.cancel",
    roleLabelOwner: "studio.sidebar.account.roleLabelOwner",
    roleLabelSkillSme: "studio.sidebar.account.roleLabelSkillSme",
    roleLabelAnyUser: "studio.sidebar.account.roleLabelAnyUser",
    revertRole: "studio.sidebar.account.revertRole",
    revertRoleError: "studio.sidebar.account.revertRoleError",
    revertRoleSuccess: "studio.sidebar.account.revertRoleSuccess",
    revertingRole: "studio.sidebar.account.revertingRole",
    signIn: "studio.sidebar.account.signIn",
    signOut: "studio.sidebar.account.signOut",
    signingOut: "studio.sidebar.account.signingOut",
    switchToReviewerView: "studio.sidebar.account.switchToReviewerView",
    switchToBuilderView: "studio.sidebar.account.switchToBuilderView",
    switchingView: "studio.sidebar.account.switchingView",
    switchViewError: "studio.sidebar.account.switchViewError",
  },
  logo: {
    home: "studio.sidebar.logo.home",
    mark: "studio.sidebar.logo.mark",
    subtitle: "studio.sidebar.logo.subtitle",
    title: "studio.sidebar.logo.title",
  },
  rail: {
    expand: "studio.sidebar.rail.expand",
    label: "studio.sidebar.rail.label",
  },
  nav: {
    dashboard: "studio.sidebar.nav.dashboard",
    data: "studio.sidebar.nav.data",
    digitalCoworkers: "studio.sidebar.nav.digitalCoworkers",
    expertAgents: "studio.sidebar.nav.expertAgents",
    observability: "studio.sidebar.nav.observability",
    test: "studio.sidebar.nav.test",
    testAndEval: "studio.sidebar.nav.testAndEval",
    datasets: "studio.sidebar.nav.datasets",
    play: "studio.sidebar.nav.play",
    quickStartGuide: "studio.sidebar.nav.quickStartGuide",
    testUdpRag: "studio.sidebar.nav.testUdpRag",
    toolkit: "studio.sidebar.nav.toolkit",
    tools: "studio.sidebar.nav.tools",
    udpData: "studio.sidebar.nav.udpData",
  },
} as const;

// Maps each fixed assumable role (BTGAI-3248) to its translation key, so
// `assumedRoleLabel` below stays a plain lookup instead of a switch.
const assumedRoleLabelKeys: Record<AssumedRole, string> = {
  owner: sidebarTranslationKeys.account.roleLabelOwner,
  skill_sme: sidebarTranslationKeys.account.roleLabelSkillSme,
  any_user: sidebarTranslationKeys.account.roleLabelAnyUser,
};

export const sidebarTranslations = {
  account: {
    defaultDisplayName: () =>
      translate(sidebarTranslationKeys.account.defaultDisplayName),
    defaultUserName: () =>
      translate(sidebarTranslationKeys.account.defaultUserName),
    menuAriaLabel: (displayName: string) =>
      translate(sidebarTranslationKeys.account.menuAriaLabel, { displayName }),
    builder: () => translate(sidebarTranslationKeys.account.builder),
    owner: () => translate(sidebarTranslationKeys.account.owner),
    reviewer: () => translate(sidebarTranslationKeys.account.reviewer),
    superAdmin: () => translate(sidebarTranslationKeys.account.superAdmin),
    actingAs: (role: string) =>
      translate(sidebarTranslationKeys.account.actingAs, { role }),
    assumeRoleAction: () =>
      translate(sidebarTranslationKeys.account.assumeRoleAction),
    assumingRole: () => translate(sidebarTranslationKeys.account.assumingRole),
    assumeRoleError: () =>
      translate(sidebarTranslationKeys.account.assumeRoleError),
    assumeRoleLabel: () =>
      translate(sidebarTranslationKeys.account.assumeRoleLabel),
    assumeRoleMenuItem: () =>
      translate(sidebarTranslationKeys.account.assumeRoleMenuItem),
    assumeRoleSuccess: () =>
      translate(sidebarTranslationKeys.account.assumeRoleSuccess),
    assumeRoleTitle: () =>
      translate(sidebarTranslationKeys.account.assumeRoleTitle),
    cancel: () => translate(sidebarTranslationKeys.account.cancel),
    assumedRoleLabel: (role: AssumedRole) =>
      translate(assumedRoleLabelKeys[role]),
    revertRole: () => translate(sidebarTranslationKeys.account.revertRole),
    revertRoleError: () =>
      translate(sidebarTranslationKeys.account.revertRoleError),
    revertRoleSuccess: () =>
      translate(sidebarTranslationKeys.account.revertRoleSuccess),
    revertingRole: () =>
      translate(sidebarTranslationKeys.account.revertingRole),
    signIn: () => translate(sidebarTranslationKeys.account.signIn),
    signOut: () => translate(sidebarTranslationKeys.account.signOut),
    signingOut: () => translate(sidebarTranslationKeys.account.signingOut),
    switchToReviewerView: () =>
      translate(sidebarTranslationKeys.account.switchToReviewerView),
    switchToBuilderView: () =>
      translate(sidebarTranslationKeys.account.switchToBuilderView),
    switchingView: () =>
      translate(sidebarTranslationKeys.account.switchingView),
    switchViewError: () =>
      translate(sidebarTranslationKeys.account.switchViewError),
  },
  logo: {
    home: () => translate(sidebarTranslationKeys.logo.home),
    mark: () => translate(sidebarTranslationKeys.logo.mark),
    subtitle: () => translate(sidebarTranslationKeys.logo.subtitle),
    title: () => translate(sidebarTranslationKeys.logo.title),
  },
  rail: {
    expand: () => translate(sidebarTranslationKeys.rail.expand),
    label: () => translate(sidebarTranslationKeys.rail.label),
  },
  nav: {
    dashboard: () => translate(sidebarTranslationKeys.nav.dashboard),
    data: () => translate(sidebarTranslationKeys.nav.data),
    digitalCoworkers: () =>
      translate(sidebarTranslationKeys.nav.digitalCoworkers),
    expertAgents: () => translate(sidebarTranslationKeys.nav.expertAgents),
    observability: () => translate(sidebarTranslationKeys.nav.observability),
    test: () => translate(sidebarTranslationKeys.nav.test),
    testAndEval: () => translate(sidebarTranslationKeys.nav.testAndEval),
    datasets: () => translate(sidebarTranslationKeys.nav.datasets),
    play: () => translate(sidebarTranslationKeys.nav.play),
    quickStartGuide: () =>
      translate(sidebarTranslationKeys.nav.quickStartGuide),
    testUdpRag: () => translate(sidebarTranslationKeys.nav.testUdpRag),
    toolkit: () => translate(sidebarTranslationKeys.nav.toolkit),
    tools: () => translate(sidebarTranslationKeys.nav.tools),
    udpData: () => translate(sidebarTranslationKeys.nav.udpData),
  },
} as const;
