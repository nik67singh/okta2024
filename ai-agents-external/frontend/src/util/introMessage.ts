export function getIntroMessage(startDate: number): Message {
	const introMessage: Message = {
		author: "bot",
		text: "How can I help you today?",
		timestamp: startDate,   
	};
	return introMessage;
}

export default getIntroMessage;
