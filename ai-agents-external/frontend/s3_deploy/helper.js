import { exec } from "child_process";

export const executeCommand = (command, path, envVariables) => {
	return new Promise((resolve, reject) => {
		const child_process = exec(command, {
			cwd: path,
			env: envVariables,
		});

        let output = "";
		child_process.stdout.on("data", (data) => {
			output += data;
			console.log(data);
		});

		child_process.stderr.on("data", (data) => {
			output += data;
			console.error(data);
		});

		child_process.on("close", (code) => {
			if (code === 0) {
				resolve(output);
			} else {
				reject(`Command failed with exit code ${code}`);
			}
		});
	});
};
