interface Message {
	timestamp?: number;
	author: "user" | "bot";
	text: string;
	sources?: Source[];
}

interface Source {
	link: string;
	title: string;
}
