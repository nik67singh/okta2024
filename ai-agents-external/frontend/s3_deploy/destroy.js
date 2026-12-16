const AWS_PROFILE = process.env.AWS_PROFILE
const DEPLOY_PATH = "../infra/environments/sandbox";

if (!AWS_PROFILE) {
	console.error("AWS_PROFILE environment variable is not set. use `export AWS_PROFILE=your_profile` to set it.");
	process.exit(1);
}

import { executeCommand } from "./helper.js";

const destroy = async () => {
	try {
		console.log("Initializing Tofu...");
		await executeCommand("tofu init -upgrade", DEPLOY_PATH, {
			...process.env,
			AWS_PROFILE,
		});

		console.log("Destroying Tofu configuration...");
		await executeCommand("tofu destroy -auto-approve", DEPLOY_PATH, {
			...process.env,
			AWS_PROFILE,
		});

		console.log("Destruction completed successfully.");
	} catch (error) {
		console.error("An error occurred:", error);
	}
};

destroy();
