"use client";

import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";

import { toSafeNavigationUrl } from "@/lib/safe-navigation-url";

// Carries a list page's full current URL (e.g. active tab + filters) through
// a create/edit detour, so Cancel/back/post-save navigation can return to
// exactly where the user left instead of a bare path that would silently
// drop query state the list page owns.
export function withReturnTo(
  destination: string,
  pathname: string,
  search: string,
): string {
  const returnTo = search ? `${pathname}?${search}` : pathname;
  const separator = destination.includes("?") ? "&" : "?";
  return `${destination}${separator}returnTo=${encodeURIComponent(returnTo)}`;
}

// Reads a `returnTo` query param back out, validating it before it reaches
// router.push. `returnTo` is attacker-controlled (it comes from the URL), so
// an unchecked value could redirect off-site or pass an unsafe scheme (e.g.
// "javascript:"). toSafeNavigationUrl rejects those; the basePath check below
// additionally scopes it to the page that's allowed to be a return target.
export function getValidatedReturnTo(
  searchParams: URLSearchParams,
  basePath: string,
  fallback: string,
): string {
  const requested = toSafeNavigationUrl(searchParams.get("returnTo"), {
    allowRootRelative: true,
  });

  const isWithinBasePath =
    requested === basePath || requested?.startsWith(`${basePath}?`);

  return requested && isWithinBasePath ? requested : fallback;
}

// Sets query params on a validated return URL, replacing any existing value.
// Post-save navigation uses it to land on the saved resource's tab even when
// the user started the flow from another tab.
export function withSearchParams(
  url: string,
  params: Record<string, string>,
): string {
  const [pathname, search = ""] = url.split("?", 2);
  const nextParams = new URLSearchParams(search);
  for (const [key, value] of Object.entries(params)) {
    nextParams.set(key, value);
  }
  const query = nextParams.toString();
  return query ? `${pathname}?${query}` : pathname;
}

// For create/edit pages. `returnTo` is the validated URL to go back to (the
// list page's `returnTo` param when it is safe and within basePath, otherwise
// fallback), for back links. `navigateBack` goes there, optionally setting
// params such as the tab to land on or a saved-notice name.
export function useReturnTo(basePath: string, fallback: string) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const returnTo = getValidatedReturnTo(searchParams, basePath, fallback);
  const navigateBack = useCallback(
    (params: Record<string, string> = {}) =>
      router.push(withSearchParams(returnTo, params)),
    [returnTo, router],
  );

  return { navigateBack, returnTo };
}

// Navigates from a list page to a create/edit destination, carrying the list
// page's current URL (tab + filters) as `returnTo` so the destination can
// return to exactly where the user left.
export function useNavigateWithReturnTo(): (destination: string) => void {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  return useCallback(
    (destination: string) =>
      router.push(withReturnTo(destination, pathname, searchParams.toString())),
    [pathname, router, searchParams],
  );
}
