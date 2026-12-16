const AWS_PROFILE = process.env.AWS_PROFILE
const DEPLOY_PATH = "../infra/environments/sandbox";

if (!AWS_PROFILE) {
	console.error("AWS_PROFILE environment variable is not set. use `export AWS_PROFILE=your_profile` to set it.");
	process.exit(1);
}

import { executeCommand } from "./helper.js";

const deploy = async () => {
	try {
		console.log("Initializing Tofu...");
		await executeCommand("tofu init -upgrade", DEPLOY_PATH, {
			...process.env,
			AWS_PROFILE,
		});

		console.log("Applying Tofu configuration...");
		await executeCommand("tofu apply -auto-approve", DEPLOY_PATH, {
			...process.env,
			AWS_PROFILE,
		});

		console.log("Provisioning completed successfully.");

		const tfOutput = await executeCommand("tofu output -json", DEPLOY_PATH, {
			...process.env,
			AWS_PROFILE,
		});

		const json_output = JSON.parse(tfOutput);
		const distribution_domain_name = json_output.distribution_domain_name.value;

		console.log(
			`Access your application at: https://${distribution_domain_name}`,
		);
	} catch (error) {
		console.error("An error occurred:", error);
	}
};

deploy();
