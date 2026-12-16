const TOS_COOKIE_NAME = "tos_accepted";
const TOS_COOKIE_VALUE = "true";
const TOS_COOKIE_EXPIRY_DAYS = 365;

export function setTOSAccepted(): void {
	const expires = new Date();
	expires.setDate(expires.getDate() + TOS_COOKIE_EXPIRY_DAYS);
	document.cookie = `${TOS_COOKIE_NAME}=${TOS_COOKIE_VALUE}; expires=${expires.toUTCString()}; path=/; SameSite=Strict`;
}

export function hasTOSAccepted(): boolean {
	if (typeof document === "undefined") return false;
	
	const cookies = document.cookie.split("; ");
	const tosCookie = cookies.find((row) =>
		row.startsWith(`${TOS_COOKIE_NAME}=`)
	);
	return tosCookie?.split("=")[1] === TOS_COOKIE_VALUE;
}

export function clearTOSAccepted(): void {
	document.cookie = `${TOS_COOKIE_NAME}=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/;`;
}
