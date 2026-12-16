import React from "react";
import { View, Text } from "@react-pdf/renderer";
import UserMessagePDF from "./UserMessagePDF";
import BotMessagePDF from "./BotMessagePDF";
import OktaLogoPDF from "./OktaLogoPDF";
import { pdfStyles } from "./pdfStyles";
import { time } from "@/util/dateTime";

type MessageContainerPDFProps = {
	message: Message;
};

const MessageContainerPDF: React.FC<MessageContainerPDFProps> = ({
	message,
}) => {
	return (
		<>
			<View style={{ height: 0 }} minPresenceAhead={60} />
			<View style={pdfStyles.messageContainer}>
				<View
					style={[
						pdfStyles.messageContentWrapper,
						message.author === "user"
							? pdfStyles.userMessageAlignment
							: pdfStyles.botMessageAlignment,
					]}
				>
					{message.author === "user" ? (
						<UserMessagePDF message={message} />
					) : (
						<BotMessagePDF message={message} />
					)}
				</View>

				{/* Avatar row - only for bot messages, positioned at bottom left */}
				{message.author === "bot" && (
					<View style={pdfStyles.avatarRow}>
						<View style={pdfStyles.botAvatarWrapper}>
							<OktaLogoPDF />
						</View>
					</View>
				)}

				{/* Timestamp */}
				{message.timestamp && (
					<View style={pdfStyles.timestampContainer}>
						<Text
							style={
								message.author === "user"
									? pdfStyles.userTimestamp
									: pdfStyles.botTimestamp
							}
						>
							{message.author === "user"
								? "Sent"
								: "Okta AI Support Agent (Beta)"}
							{" • "}
							{time(message.timestamp).toTime()}
						</Text>
					</View>
				)}
			</View>
		</>
	);
};

export default MessageContainerPDF;
