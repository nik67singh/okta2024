document.addEventListener("DOMContentLoaded", () => {
	const sendRequestButton = document.getElementById("sendRequestButton");
	if (sendRequestButton) {
		sendRequestButton.addEventListener("click", sendRequest);
	}
});

async function sendRequest() {
	const method = document.getElementById("method").value;
	const url = document.getElementById("url").value;
	const token = document.getElementById("token").value;
	const bodyContent = document.getElementById("jsonBody").value;
	const output = document.getElementById("responseOutput");

	output.textContent = "Loading...";

	const headers = {
		"Content-Type": "application/json",
	};

	if (token) {
		headers["Authorization"] = `Bearer ${token}`;
	}

	const options = {
		method: method,
		headers: headers,
	};

	try {
		const response = await fetch(url, options);
		const contentType = response.headers.get("content-type");

		if (contentType && contentType.includes("application/json")) {
			const data = await response.json();
			output.textContent = JSON.stringify(data, null, 2);
		} else {
			const text = await response.text();
			output.textContent = text;
		}
	} catch (error) {
		output.textContent = "Error: " + error.message;
	}
}
