import { Message } from "../../types/ChatTypes";
import { webStyles } from "./styles/chatStyles";

type UserMessageProps = {
	message: Message;
};

export default function UserMessage({ message }: UserMessageProps) {
	return (
		<div
			style={{
				display: "flex",
				flexDirection: "column",
				alignItems: "flex-end",
			}}
		>
			<div style={{ position: "relative", display: "inline-block" }}>
				<div style={webStyles.userBubble}>
					<p style={{ lineHeight: "1.6" }}>{message.text}</p>
				</div>
			</div>
		</div>
	);
}
