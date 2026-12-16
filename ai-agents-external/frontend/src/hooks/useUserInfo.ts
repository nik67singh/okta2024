import { useEffect, useState } from "react";

type UserInfoResponse = {
	sub: string;
	email: string;
	name: string;
};

export type UseUserInfoResult = {
	sub: string | null;
	email: string | null;
	name: string | null;
	loggedIn: boolean;
	loading: boolean;
};

type CachedUserInfo = {
	value: UseUserInfoResult;
	expiresAt: number;
};

const CACHE_TTL_MS = 5 * 60 * 1000;

const LOGGED_OUT_RESULT: UseUserInfoResult = {
	sub: null,
	email: null,
	name: null,
	loggedIn: false,
	loading: false,
};

const LOADING_RESULT: UseUserInfoResult = {
	sub: null,
	email: null,
	name: null,
	loggedIn: false,
	loading: true,
};

const userInfoCache = new Map<string, CachedUserInfo>();
const inFlightRequests = new Map<string, Promise<UseUserInfoResult>>();

function getCachedUserInfo(url: string): UseUserInfoResult | null {
	const entry = userInfoCache.get(url);

	if (!entry) {
		return null;
	}

	if (entry.expiresAt <= Date.now()) {
		userInfoCache.delete(url);
		return null;
	}

	return entry.value;
}

async function fetchAndCacheUserInfo(url: string): Promise<UseUserInfoResult> {
	const existingRequest = inFlightRequests.get(url);

	if (existingRequest) {
		return existingRequest;
	}

	// Reuse the same in-flight request so concurrent hook calls do not refetch.
	const request = (async (): Promise<UseUserInfoResult> => {
		try {
			const res = await fetch(url, {
				method: "GET",
				credentials: "include",
			});

			if (!res.ok) {
				return LOGGED_OUT_RESULT;
			}

			const data: UserInfoResponse = await res.json();

			return {
				sub: data.sub,
				email: data.email,
				name: data.name,
				loggedIn: true,
				loading: false,
			};
		} catch {
			return LOGGED_OUT_RESULT;
		}
	})()
		.then((value) => {
			if (value.loggedIn) {
				userInfoCache.set(url, {
					value,
					expiresAt: Date.now() + CACHE_TTL_MS,
				});
			}

			return value;
		})
		.finally(() => {
			inFlightRequests.delete(url);
		});

	inFlightRequests.set(url, request);

	return request;
}

export function clearUserInfoCache(url: string): void {
	userInfoCache.delete(url);
	inFlightRequests.delete(url);
}

export default function useUserInfo(url: string, enabled = true): UseUserInfoResult {
	const [result, setResult] = useState<UseUserInfoResult>(() => {
		return enabled ? (getCachedUserInfo(url) ?? LOADING_RESULT) : LOADING_RESULT;
	});

	useEffect(() => {
		if (!enabled) return;

		let isCanceled = false;

		const cached = getCachedUserInfo(url);

		if (cached) {
			setResult(cached);
			return;
		}

		setResult(LOADING_RESULT);

		fetchAndCacheUserInfo(url).then((value) => {
			if (!isCanceled) {
				setResult(value);
			}
		});

		return () => {
			isCanceled = true;
		};
	}, [url, enabled]);

	return result;
}
