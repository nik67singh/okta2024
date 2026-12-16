import { View, Text, Link, Image } from "@react-pdf/renderer";
import { Message } from "../../../types/ChatTypes";
import { pdfStyles } from "./pdfStyles";
import { Streamdown, defaultRehypePlugins } from "streamdown";
import {
	h1Streamdown,
	h2Streamdown,
	h3Streamdown,
	h4Streamdown,
	h5Streamdown,
	h6Streamdown,
	pStreamdown,
	strongStreamdown,
	emStreamdown,
	ulStreamdown,
	olStreamdown,
	liStreamdown,
	aStreamdown,
	codeStreamdown,
	preStreamdown,
	blockquoteStreamdown,
	tableStreamdown,
	theadStreamdown,
	tbodyStreamdown,
	trStreamdown,
	thStreamdown,
	tdStreamdown,
	imgStreamdown,
	hrStreamdown,
	supStreamdown,
	subStreamdown,
	sectionStreamdown,
	spanStreamdown,
} from "./streamdownPDFComponents";

type BotMessagePDFProps = {
	message: Message;
};

/**
 * PDF version of BotMessage component using @react-pdf/renderer.
 * Renders the full message text (no streaming animation in PDF).
 */

export default function BotMessagePDF({ message }: BotMessagePDFProps) {
	return (
		<View style={[pdfStyles.flexColumn, pdfStyles.alignStart]}>
			<View style={pdfStyles.botBubble}>
				<Streamdown
					mode="static"
					rehypePlugins={[defaultRehypePlugins.raw]}
					components={{
						h1: h1Streamdown,
						h2: h2Streamdown,
						h3: h3Streamdown,
						h4: h4Streamdown,
						h5: h5Streamdown,
						h6: h6Streamdown,
						p: pStreamdown,
						strong: strongStreamdown,
						em: emStreamdown,
						ul: ulStreamdown, // needed to change
						ol: olStreamdown,
						li: liStreamdown,
						a: aStreamdown,
						code: codeStreamdown,
						pre: preStreamdown,
						blockquote: blockquoteStreamdown,
						table: tableStreamdown,
						thead: theadStreamdown,
						tbody: tbodyStreamdown,
						tr: trStreamdown,
						th: thStreamdown,
						td: tdStreamdown,
						img: imgStreamdown,
						hr: hrStreamdown,
						sup: supStreamdown,
						sub: subStreamdown,
						section: sectionStreamdown,
						span: spanStreamdown,
					}}
				>
					{message.text}
				</Streamdown>

				{message.sources && message.sources.length > 0 && (
					<>
						<View style={pdfStyles.divider} />
						<Text style={pdfStyles.referenceTitle}>References</Text>
						<View style={pdfStyles.referenceList}>
							{message.sources.map((s, idx) => (
								<View key={idx} style={pdfStyles.referenceItem}>
									<Text>
										{idx + 1}.{" "}
										<Link src={s.link} style={pdfStyles.referenceLink}>
											{s.title || s.link}
										</Link>
									</Text>
								</View>
							))}
						</View>
					</>
				)}
			</View>
		</View>
	);
}
