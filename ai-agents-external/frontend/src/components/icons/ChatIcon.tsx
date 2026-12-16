type Props = { text?: string | number };

export default function ChatIcon({ text }: Props) {
	return (
		<svg
			xmlns="http://www.w3.org/2000/svg"
			width="24"
			height="22"
			viewBox="0 0 25 22"
			fill="none"
		>
			<path
				d="M24.2812 21.4529H11.2169C5.03211 21.4529 0 16.6412 0 10.7264C0 4.81164 5.03211 0 11.2169 0C17.4017 0 22.4338 4.81164 22.4338 10.7264V18.269C22.4338 19.174 22.9192 20.1404 24.2813 20.1404L24.2812 21.4529ZM11.2169 1.3125C5.75586 1.3125 1.3125 5.5354 1.3125 10.7264C1.3125 15.9175 5.75585 20.1404 11.2169 20.1404H21.6648C21.2974 19.5841 21.1213 18.9159 21.1213 18.269V10.7264C21.1213 5.5354 16.678 1.3125 11.2169 1.3125Z"
				fill="#FFFEFA"
			/>
			{text !== undefined && (
				<text
					x="50%"
					y="50%"
					textAnchor="middle"
					dominantBaseline="central"
					fill="#FFFFFF"
					style={{
						fontSize: 12,
						fontFamily: "inherit",
						userSelect: "none",
                        color: "#FFFFFF"
					}}
				>
					{text}
				</text>
			)}
		</svg>
	);
}
