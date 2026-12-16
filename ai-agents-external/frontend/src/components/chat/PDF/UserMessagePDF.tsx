import React from "react";
import { View, Text } from "@react-pdf/renderer";
import { Message } from "../../../types/ChatTypes";
import { pdfStyles } from "./pdfStyles";

type UserMessagePDFProps = {
	message: Message;
};

/**
 * PDF version of UserMessage component using @react-pdf/renderer.
 */
export default function UserMessagePDF({ message }: UserMessagePDFProps) {
	return (
		<View style={[pdfStyles.flexColumn, pdfStyles.alignEnd]}>
			<View style={pdfStyles.userBubble}>
				<Text style={pdfStyles.messageText}>{message.text}</Text>
			</View>
		</View>
	);
}
