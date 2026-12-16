import OktaLogo from "../icons/OktaLogo";
import { webStyles } from "./styles/chatStyles";
import { time } from "@/util/dateTime";
import { useTimezone } from "@/hooks/useTimezone";

type JoinedAlertProps = {
	timestamp: number;
};

export default function JoinedAlert({ timestamp }: JoinedAlertProps) {
	const tz = useTimezone();
	return (
		<div
			style={{
				display: "flex",
				alignItems: "center",
				justifyContent: "center",
				whiteSpace: "nowrap",
			}}
		>
			<div
				style={{
					...webStyles.avatarGutter,
					transform: "scale(0.7)",
					width: 45,
				}}
			>
				<div style={{ ...webStyles.botAvatarWrapper, alignSelf: "flex-end" }}>
					<OktaLogo />
				</div>
			</div>
			<div style={{ font: "var(--secondary-font-size-11)", color: "#000000" }}>
				Okta Support Agent (Beta) joined {" • "}
				{time(timestamp).toTime(tz)}
			</div>
		</div>
	);
}
