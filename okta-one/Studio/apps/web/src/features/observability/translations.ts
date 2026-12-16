import { translate } from "@/locales/translator";

export const observabilityT = {
  title: () => translate("studio.observability.title"),
  description: () => translate("studio.observability.description"),
  connectToDex: () => translate("studio.observability.connectToDex"),
  tabs: {
    userFeedback: () => translate("studio.observability.tabs.userFeedback"),
    evalChatHistory: () =>
      translate("studio.observability.tabs.evalChatHistory"),
  },
  filters: {
    coworkers: () => translate("studio.observability.filters.coworkers"),
    agents: () => translate("studio.observability.filters.agents"),
    routedSkills: () => translate("studio.observability.filters.routedSkills"),
    feedbackType: () => translate("studio.observability.filters.feedbackType"),
    misroutedSkills: () =>
      translate("studio.observability.filters.misroutedSkills"),
    startDate: () => translate("studio.observability.filters.startDate"),
    endDate: () => translate("studio.observability.filters.endDate"),
    dateRange: () => translate("studio.observability.filters.dateRange"),
    apply: () => translate("studio.observability.filters.apply"),
    timeZone: () => translate("studio.observability.filters.timeZone"),
    utc: () => translate("studio.observability.filters.utc"),
    pacificTime: () => translate("studio.observability.filters.pacificTime"),
    loadAgentsFailed: () =>
      translate("studio.observability.filters.loadAgentsFailed"),
    noAgents: () => translate("studio.observability.filters.noAgents"),
    missingAgents: () =>
      translate("studio.observability.filters.missingAgents"),
    missingDates: () => translate("studio.observability.filters.missingDates"),
    invalidDateOrder: () =>
      translate("studio.observability.filters.invalidDateOrder"),
  },
  common: {
    retry: () => translate("studio.observability.common.retry"),
    search: () => translate("studio.observability.common.search"),
  },
  userFeedback: {
    title: (count: number) =>
      translate("studio.observability.userFeedback.title", { count }),
    visibilityTooltip: () =>
      translate("studio.observability.userFeedback.visibilityTooltip"),
    download: () => translate("studio.observability.userFeedback.download"),
    empty: () => translate("studio.observability.userFeedback.empty"),
    loadError: () => translate("studio.observability.userFeedback.loadError"),
    permissionError: () =>
      translate("studio.observability.userFeedback.permissionError"),
    helpful: () => translate("studio.observability.userFeedback.helpful"),
    notHelpful: () => translate("studio.observability.userFeedback.notHelpful"),
    columns: {
      feedbackId: () =>
        translate("studio.observability.userFeedback.columns.feedbackId"),
      messageId: () =>
        translate("studio.observability.userFeedback.columns.messageId"),
      helpful: () =>
        translate("studio.observability.userFeedback.columns.helpful"),
      question: () =>
        translate("studio.observability.userFeedback.columns.question"),
      feedback: () =>
        translate("studio.observability.userFeedback.columns.feedback"),
      misroutedSkill: () =>
        translate("studio.observability.userFeedback.columns.misroutedSkill"),
      routedSkill: () =>
        translate("studio.observability.userFeedback.columns.routedSkill"),
      agentName: () =>
        translate("studio.observability.userFeedback.columns.agentName"),
      answer: () =>
        translate("studio.observability.userFeedback.columns.answer"),
      threadId: () =>
        translate("studio.observability.userFeedback.columns.threadId"),
      userEmail: () =>
        translate("studio.observability.userFeedback.columns.userEmail"),
      userId: () =>
        translate("studio.observability.userFeedback.columns.userId"),
      reason: () =>
        translate("studio.observability.userFeedback.columns.reason"),
      comment: () =>
        translate("studio.observability.userFeedback.columns.comment"),
      createdAt: () =>
        translate("studio.observability.userFeedback.columns.createdAt"),
      created: () =>
        translate("studio.observability.userFeedback.columns.created"),
      updatedAt: () =>
        translate("studio.observability.userFeedback.columns.updatedAt"),
      sourceDocs: () =>
        translate("studio.observability.userFeedback.columns.sourceDocs"),
      runId: () => translate("studio.observability.userFeedback.columns.runId"),
      channel: () =>
        translate("studio.observability.userFeedback.columns.channel"),
    },
  },
  evalChatHistory: {
    title: () => translate("studio.observability.evalChatHistory.title"),
    download: () => translate("studio.observability.evalChatHistory.download"),
    downloadUnavailable: () =>
      translate("studio.observability.evalChatHistory.downloadUnavailable"),
    loadError: () =>
      translate("studio.observability.evalChatHistory.loadError"),
    empty: () => translate("studio.observability.evalChatHistory.empty"),
    agentCount: (count: number) =>
      translate(
        count === 1
          ? "studio.observability.evalChatHistory.agentCountOne"
          : "studio.observability.evalChatHistory.agentCountOther",
        { count },
      ),
    columns: {
      question: () =>
        translate("studio.observability.evalChatHistory.columns.question"),
      agentsSelected: () =>
        translate(
          "studio.observability.evalChatHistory.columns.agentsSelected",
        ),
      threadId: () =>
        translate("studio.observability.evalChatHistory.columns.threadId"),
    },
  },
};
