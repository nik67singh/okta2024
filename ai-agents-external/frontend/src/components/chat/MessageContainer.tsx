import React from "react";
import { motion } from "framer-motion";
import UserMessage from "./UserMessage";
import BotMessage from "./BotMessage";
import OktaLogo from "../icons/OktaLogo";
import { webStyles } from "./styles/chatStyles";
import { time } from "@/util/dateTime";
import { useTimezone } from "@/hooks/useTimezone";

function MessageTimestamp({ message }: { message: Message }) {
	const tz = useTimezone();
	if (!message.timestamp) return null;
	return (
		<div
			style={
				message.author === "user"
					? webStyles.userTimestamp
					: webStyles.botTimestamp
			}
		>
			{message.author === "user" ? "Sent" : "Okta AI Support Agent (Beta) "}
			{"   •   "}
			{time(message.timestamp).toTime(tz)}
		</div>
	);
}

type Props = {
	message: Message;
	animateMessage?: boolean;
	onFinished?: () => void;
	frozen?: boolean;
};

const MessageContainer: React.FC<Props> = ({
	message,
	onFinished,
	animateMessage = true,
	frozen = false,
}) => {
	return (
		<div
			style={{
				display: "flex",
				padding: "12px 8px",
				alignItems: "flex-end",
				marginBottom: 16,
			}}
		>
			{message.author === "bot" ? (
				<div style={webStyles.avatarGutter}>
					<div style={{ ...webStyles.botAvatarWrapper, alignSelf: "flex-end" }}>
						<OktaLogo />
					</div>
				</div>
			) : (
				<div style={webStyles.avatarGutter} />
			)}

			<div
				style={{
					flex: 1,
					display: "flex",
					alignItems: "flex-start",
					justifyContent:
						message.author === "user" ? "flex-end" : "flex-start",
				}}
			>
				<div style={{ display: "flex", flexDirection: "column" }}>
					<div style={{ position: "relative", display: "inline-block" }}>
						{message.author === "user" ? (
							<motion.div
								initial={{ opacity: 0, y: 8, scale: 0.5 }}
								animate={{ opacity: 1, y: 0, scale: 1 }}
								transition={{ duration: 0.18, ease: "easeOut" }}
								style={{ display: "inline-block" }}
							>
								<UserMessage message={message} />
							</motion.div>
						) : (
							<BotMessage
								message={message}
								animated={animateMessage}
								onFinished={onFinished || (() => {})}
								frozen={frozen}
							/>
						)}

						<MessageTimestamp message={message} />
					</div>
				</div>
			</div>

			<div style={{ width: 12 }} />
		</div>
	);
};

export default MessageContainer;
