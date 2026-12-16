import { View, Text, Link, Image } from "@react-pdf/renderer";
import { pdfStyles } from "./pdfStyles";
import React from "react";

const LINE_HEIGHT = 1.6;
const MARGIN_TOP = 8;

// Helper to filter out string/whitespace children that can't be direct View children
const filterStringChildren = (children: React.ReactNode): React.ReactNode => {
	return React.Children.toArray(children).filter(
		(child) => typeof child !== "string" || child.trim() !== "",
	);
};

export const h1Streamdown = ({ children }: any) => (
	<Text
		style={{
			fontSize: 22,
			fontWeight: 700,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Text>
);
export const h2Streamdown = ({ children }: any) => (
	<Text
		style={{
			fontSize: 18,
			fontWeight: 700,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Text>
);
export const h3Streamdown = ({ children }: any) => (
	<Text
		style={{
			fontSize: 16,
			fontWeight: 700,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Text>
);
export const h4Streamdown = ({ children }: any) => (
	<Text
		style={{
			fontSize: 14,
			fontWeight: 700,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Text>
);
export const h5Streamdown = ({ children }: any) => (
	<Text
		style={{
			fontSize: 12,
			fontWeight: 700,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Text>
);
export const h6Streamdown = ({ children }: any) => (
	<Text
		style={{
			fontSize: 10,
			fontWeight: 700,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Text>
);
export const pStreamdown = ({ children }: any) => (
	<Text
		style={{
			...pdfStyles.messageText,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Text>
);
export const strongStreamdown = ({ children }: any) => (
	<Text style={{ fontWeight: 700 }}>{children}</Text>
);
export const emStreamdown = ({ children }: any) => (
	<Text style={{ fontStyle: "italic" }}>{children}</Text>
);
export const ulStreamdown = ({ children }: any) => (
	<View style={{ marginTop: MARGIN_TOP }}>
		{filterStringChildren(children)}
	</View>
);
export const olStreamdown = ({ children }: any) => (
	<View style={{ marginTop: MARGIN_TOP }}>
		{filterStringChildren(children)}
	</View>
);
export const liStreamdown = ({ children }: any) => (
	<Text style={{ lineHeight: 1.3, paddingLeft: 16 }}>• {children}</Text>
);
export const aStreamdown = ({ children, href }: any) => (
	<Link
		src={href}
		style={{
			...pdfStyles.referenceLink,
			lineHeight: LINE_HEIGHT,
			marginTop: MARGIN_TOP,
		}}
	>
		{children}
	</Link>
);
export const codeStreamdown = ({ children }: any) => (
	<Text
		style={{
			fontStyle: "italic", // TODO: change to monospace font if available
			backgroundColor: "#f5f5f5",
		}}
	>
		{children}
	</Text>
);
export const preStreamdown = ({ children }: any) => (
	<View
		style={{
			backgroundColor: "#f5f5f5",
			padding: 8,
			marginTop: MARGIN_TOP,
		}}
	>
		<Text style={{ fontStyle: "italic" }}>{children}</Text>
	</View>
);
export const blockquoteStreamdown = ({ children }: any) => (
	<View
		style={{
			borderLeftWidth: 2,
			borderLeftColor: "#ccc",
			paddingLeft: 8,
			marginTop: MARGIN_TOP,
		}}
	>
		<Text style={{ color: "#555", lineHeight: LINE_HEIGHT }}>{children}</Text>
	</View>
);
export const tableStreamdown = ({ children }: any) => (
	<View
		style={{
			marginTop: MARGIN_TOP,
			borderWidth: 1,
			borderColor: "#ddd",
		}}
	>
		{filterStringChildren(children)}
	</View>
);
export const theadStreamdown = ({ children }: any) => (
	<View style={{ backgroundColor: "#f5f5f5" }}>
		{filterStringChildren(children)}
	</View>
);
export const tbodyStreamdown = ({ children }: any) => (
	<View>{filterStringChildren(children)}</View>
);
export const trStreamdown = ({ children }: any) => (
	<View
		style={{
			flexDirection: "row",
			borderBottomWidth: 1,
			borderBottomColor: "#ddd",
		}}
	>
		{filterStringChildren(children)}
	</View>
);
export const thStreamdown = ({ children }: any) => (
	<Text
		style={{
			flex: 1,
			padding: 6,
			fontWeight: 700,
			fontSize: 10,
			borderRightWidth: 1,
			borderRightColor: "#ddd",
		}}
	>
		{children}
	</Text>
);
export const tdStreamdown = ({ children }: any) => (
	<Text
		style={{
			flex: 1,
			padding: 6,
			fontSize: 10,
			borderRightWidth: 1,
			borderRightColor: "#ddd",
		}}
	>
		{children}
	</Text>
);
export const imgStreamdown = ({ src, alt }: any) => (
	<Image
		src={src}
		style={{
			maxWidth: "100%",
			marginTop: MARGIN_TOP,
		}}
	/>
);
export const hrStreamdown = () => (
	<View
		style={{
			borderBottomWidth: 1,
			borderBottomColor: "#ccc",
			marginTop: MARGIN_TOP,
			marginBottom: MARGIN_TOP,
		}}
	/>
);
export const supStreamdown = ({ children }: any) => (
	<Text style={{ fontSize: 8, lineHeight: LINE_HEIGHT }}>{children}</Text>
);
export const subStreamdown = ({ children }: any) => (
	<Text style={{ fontSize: 8, lineHeight: LINE_HEIGHT }}>{children}</Text>
);
export const sectionStreamdown = ({ children }: any) => (
	<View style={{ marginTop: MARGIN_TOP }}>
		<Text>{filterStringChildren(children)}</Text>
	</View>
);
export const spanStreamdown = ({ children }: any) => (
	<Text style={{ lineHeight: LINE_HEIGHT }}>{children}</Text>
);
