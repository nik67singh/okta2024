/**
 * Shared style constants for chat components.
 * Used by both web (React DOM) and PDF (@react-pdf/renderer) versions.
 */

// Color tokens
export const colors = {
	darkNeutral25: "var(--color-dark-neutral-25, #191919)",
	botBubbleBackground: "rgba(255, 255, 255, 0.50)",
	userBubbleBackground: "#B6C9FF",
	avatarBackground: "#3F59E4",
	dividerBackground: "rgba(0,0,0,0.06)",
	shadowColor: "rgba(0, 0, 0, 0.10)",
	avatarShadow: "rgba(0,0,0,0.12)",
};

// Typography
export const typography = {
	primaryFontSize: 14,
	secondaryFontSize: 11,
	referenceTitleFontSize: 14,
	referenceListFontSize: 13,
	timestampFontSize: 9,
	lineHeight: 1.6,
	fontFamily: "Aeonik-Regular",
};

// Spacing
export const spacing = {
	bubblePaddingVertical: 10,
	bubblePaddingHorizontal: 12,
	containerPaddingVertical: 12,
	containerPaddingHorizontal: 8,
	messageMarginBottom: 16,
	avatarSize: 42,
	avatarMarginRight: 8,
	avatarGutterWidth: 56,
	rightGutterWidth: 12,
};

// Border radius
export const borderRadius = {
	bubble: 20,
	avatar: 21, // half of avatarSize for circle
	divider: 2,
	timestamp: 6,
};

// Web-specific styles (React.CSSProperties)
export const webStyles = {
	botBubble: {
		color: "#000000",
		padding: `${spacing.bubblePaddingVertical}px ${spacing.bubblePaddingHorizontal}px`,
		maxWidth: "100%",
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		fontWeight: 400,
		overflowWrap: "anywhere",
		wordBreak: "break-word",
		borderRadius: `${borderRadius.bubble}px ${borderRadius.bubble}px ${borderRadius.bubble}px 0`,
		background: colors.botBubbleBackground,
		boxShadow: `0 0 12px 0 ${colors.shadowColor}`,
	} as React.CSSProperties,

	userBubble: {
		color: "#000000",
		padding: `${spacing.bubblePaddingVertical}px ${spacing.bubblePaddingHorizontal}px`,
		maxWidth: "100%",
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		fontWeight: 400,
		borderRadius: `${borderRadius.bubble}px ${borderRadius.bubble}px 0 ${borderRadius.bubble}px`,
		background: colors.userBubbleBackground,
		boxShadow: `0 0 12px 0 ${colors.shadowColor}`,
	} as React.CSSProperties,

	link: {
		fontSize: typography.primaryFontSize,
		fontFamily: typography.fontFamily,
		color: colors.darkNeutral25,
		fontWeight: 600,
		textDecoration: "underline",
		overflowWrap: "anywhere",
		wordBreak: "break-word",
	} as React.CSSProperties,

	botAvatarWrapper: {
		width: spacing.avatarSize,
		height: spacing.avatarSize,
		background: colors.avatarBackground,
		display: "flex",
		borderRadius: "50%",
		alignItems: "center",
		justifyContent: "center",
		boxShadow: `0 2px 6px ${colors.avatarShadow}`,
		flex: `0 0 ${spacing.avatarSize}px`,
		marginRight: spacing.avatarMarginRight,
		marginLeft: 0,
	} as React.CSSProperties,

	avatarGutter: {
		width: spacing.avatarGutterWidth,
		display: "flex",
		alignItems: "flex-end",
		justifyContent: "flex-start",
		height: "100%",
	} as React.CSSProperties,

	botTimestamp: {
		position: "absolute",
		bottom: -25,
		whiteSpace: "nowrap",
		fontSize: typography.timestampFontSize,
		fontFamily: typography.fontFamily,
		fontWeight: 500,
		lineHeight: "16px",
		color: "#000000",
	} as React.CSSProperties,

	userTimestamp: {
		position: "absolute",
		right: 0,
		bottom: -25,
		whiteSpace: "nowrap",
		fontSize: typography.timestampFontSize,
		fontFamily: typography.fontFamily,
		fontWeight: 500,
		lineHeight: "16px",
		color: "#000000",
	} as React.CSSProperties,

	divider: {
		height: "1px",
		background: colors.dividerBackground,
		width: "100%",
		margin: "8px 0",
		borderRadius: `${borderRadius.divider}px`,
	} as React.CSSProperties,

	referenceTitle: {
		fontSize: typography.referenceTitleFontSize,
		color: colors.darkNeutral25,
		fontWeight: 600,
		letterSpacing: "0.2px",
	} as React.CSSProperties,

	referenceList: {
		margin: "13px 0 0 18px",
		padding: 0,
		fontSize: typography.referenceListFontSize,
		color: colors.darkNeutral25,
		lineHeight: typography.lineHeight,
	} as React.CSSProperties,

	referenceItem: {
		margin: "6px 0",
	} as React.CSSProperties,

	listItem: {
		marginLeft: "25px",
		listStylePosition: "outside" as const,
		lineHeight: typography.lineHeight,
	} as React.CSSProperties,

	paragraph: {
		lineHeight: typography.lineHeight,
	} as React.CSSProperties,
};
