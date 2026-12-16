export default function Summary() {
	const styles = {
		container: {
			width: "min(96%, var(--layout-content-width))",
			display: "flex",
			flexDirection: "column",
			alignItems: "flex-start",
			justifyContent: "center",
			textAlign: "left",
			margin: "50px auto",
		} as React.CSSProperties,
		title: {
			font: "var(--primary-font-size-32)",
			margin: "0",
		} as React.CSSProperties,
		description: {
			font: "var(--primary-font-inter-size-18)",
			margin: "0",
		} as React.CSSProperties,
	};

	return (
		<div style={styles.container}>
			<p style={styles.title}>Customer Support Bot POC</p>
			<p style={styles.description}>
				Okta is building a custom AI-powered chatbot for the Help Center to
				improve support efficiency and customer experience. We are moving away
				from Salesforce Agentforce to avoid an excess of million-dollar+ annual
				costs and reduce vendor dependency. A custom solution on Okta’s internal
				AI platform gives us greater control, flexibility, security, and deeper
				product integration. It also enables “customer zero” learning,
				accelerating innovation with Okta security product suite. The initiative
				should reduce operating costs, increase self-service resolution, and
				create a scalable foundation for growth.
			</p>
		</div>
	);
}
