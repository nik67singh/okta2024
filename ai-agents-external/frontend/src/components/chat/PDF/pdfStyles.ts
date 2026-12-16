import { StyleSheet } from "@react-pdf/renderer";
import {
	colors,
	typography,
	spacing,
	borderRadius,
} from "../styles/chatStyles";

/**
 * PDF-specific styles using @react-pdf/renderer StyleSheet.
 * These mirror the web styles but are adapted for react-pdf's style system.
 */
export const pdfStyles = StyleSheet.create({
	// Message container styles
	messageContainer: {
		display: "flex",
		flexDirection: "column",
		paddingTop: spacing.containerPaddingVertical,
		paddingBottom: spacing.containerPaddingVertical,
		paddingRight: spacing.containerPaddingHorizontal + spacing.rightGutterWidth,
		paddingLeft: spacing.containerPaddingHorizontal + spacing.avatarGutterWidth,
		marginBottom: spacing.messageMarginBottom,
	},

	// Avatar row - positioned to align with bottom of message bubble
	avatarRow: {
		display: "flex",
		flexDirection: "row",
		alignItems: "flex-end",
		marginTop: -spacing.avatarSize,
		marginLeft: -spacing.avatarGutterWidth,
		height: spacing.avatarSize,
	},

	botAvatarWrapper: {
		width: spacing.avatarSize,
		height: spacing.avatarSize,
		backgroundColor: colors.avatarBackground,
		borderRadius: borderRadius.avatar,
		display: "flex",
		alignItems: "center",
		justifyContent: "center",
		marginRight: spacing.avatarMarginRight,
	},

	avatarText: {
		color: "#FFFFFF",
		fontSize: 12,
		fontWeight: "bold",
	},

	messageContentWrapper: {
		display: "flex",
		flexDirection: "column",
	},

	botMessageAlignment: {
		alignItems: "flex-start",
	},

	userMessageAlignment: {
		alignItems: "flex-end",
	},

	// Bot message styles
	botBubble: {
		color: colors.darkNeutral25,
		paddingVertical: spacing.bubblePaddingVertical,
		paddingHorizontal: spacing.bubblePaddingHorizontal,
		maxWidth: "85%",
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		borderTopLeftRadius: borderRadius.bubble,
		borderTopRightRadius: borderRadius.bubble,
		borderBottomRightRadius: borderRadius.bubble,
		borderBottomLeftRadius: 0,
		backgroundColor: "#FFFFFF",
	},

	// User message styles
	userBubble: {
		color: colors.darkNeutral25,
		paddingVertical: spacing.bubblePaddingVertical,
		paddingHorizontal: spacing.bubblePaddingHorizontal,
		maxWidth: "85%",
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		borderTopLeftRadius: borderRadius.bubble,
		borderTopRightRadius: borderRadius.bubble,
		borderBottomRightRadius: 0,
		borderBottomLeftRadius: borderRadius.bubble,
		backgroundColor: colors.userBubbleBackground,
	},

	// Text styles
	messageText: {
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		lineHeight: typography.lineHeight,
		color: colors.darkNeutral25,
	},

	link: {
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		fontWeight: "bold",
		textDecoration: "underline",
		color: colors.darkNeutral25,
	},

	// References section
	divider: {
		height: 1,
		backgroundColor: colors.dividerBackground,
		width: "100%",
		marginTop: 8,
		marginBottom: 8,
	},

	referenceTitle: {
		fontSize: typography.referenceTitleFontSize,
		color: colors.darkNeutral25,
		fontWeight: "bold",
		fontFamily: typography.fontFamily,
	},

	referenceList: {
		marginTop: 13,
		marginLeft: 18,
		padding: 0,
	},

	referenceItem: {
		marginTop: 6,
		marginBottom: 6,
		fontSize: typography.referenceListFontSize,
		color: colors.darkNeutral25,
		fontFamily: typography.fontFamily,
	},

	referenceLink: {
		fontSize: typography.referenceListFontSize,
		fontFamily: typography.fontFamily,
		fontWeight: "medium",
		textDecoration: "underline",
		color: colors.darkNeutral25,
		lineHeight: 1.3,
	},

	// List styles
	listItem: {
		marginLeft: 25,
		lineHeight: typography.lineHeight,
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
	},

	paragraph: {
		lineHeight: typography.lineHeight,
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		marginBottom: 4,
	},

	// Timestamp styles
	timestampContainer: {
		marginTop: 4,
	},

	botTimestamp: {
		fontSize: typography.timestampFontSize,
		color: colors.darkNeutral25,
		opacity: 0.9,
		fontFamily: typography.fontFamily,
	},

	userTimestamp: {
		fontSize: typography.timestampFontSize,
		color: colors.darkNeutral25,
		opacity: 0.9,
		fontFamily: typography.fontFamily,
		textAlign: "right",
	},

	// Layout helpers
	flexColumn: {
		display: "flex",
		flexDirection: "column",
	},

	flexRow: {
		display: "flex",
		flexDirection: "row",
	},

	alignStart: {
		alignItems: "flex-start",
	},

	alignEnd: {
		alignItems: "flex-end",
	},
});
