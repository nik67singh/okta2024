import { useMemo } from "react";

/**
 * Determines whether the user has an active Salesforce session.
 * Returns true if:
 * - A Salesforce user ID was passed in from the host page (LWC)
 */
export default function checkSalesforceSessionExists(sfUserId?: string): boolean {
	return useMemo(() => {
		// null, undefined, blank, or empty string → no session
		if (!sfUserId || sfUserId.trim().length === 0) {
			return false;
		}

		// Salesforce User IDs start with "005" (User object key prefix)
		return sfUserId.startsWith("005");
	}, [sfUserId]);
}
