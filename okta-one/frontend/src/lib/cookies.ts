const FIRST_TIME_LOGIN_COOKIE = 'isFirstTimeLoggingIn';
const DEX_ON_SLACK_MODAL_COOKIE = 'hasSeenDexOnSlackModal';

function hasCookie(name: string): boolean {
  if (typeof document === 'undefined') return false;
  return document.cookie.split('; ').some((c) => c.startsWith(`${name}=`));
}

function setCookie(name: string, value: string): void {
  if (typeof document === 'undefined') return;
  const expires = new Date();
  expires.setFullYear(expires.getFullYear() + 1);
  document.cookie = `${name}=${value}; expires=${expires.toUTCString()}; path=/; SameSite=Lax; Secure`;
}

function clearCookie(name: string): void {
  if (typeof document === 'undefined') return;
  document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 UTC; path=/; SameSite=Lax`;
}

export function getIsFirstTimeLoggingIn(): boolean {
  return !hasCookie(FIRST_TIME_LOGIN_COOKIE);
}

export function setFirstTimeLoginComplete(): void {
  setCookie(FIRST_TIME_LOGIN_COOKIE, 'false');
}

export function clearFirstTimeLoginCookie(): void {
  clearCookie(FIRST_TIME_LOGIN_COOKIE);
}

export function getHasSeenDexOnSlackModal(): boolean {
  return hasCookie(DEX_ON_SLACK_MODAL_COOKIE);
}

export function setHasSeenDexOnSlackModal(): void {
  setCookie(DEX_ON_SLACK_MODAL_COOKIE, 'true');
}

export function clearHasSeenDexOnSlackModalCookie(): void {
  clearCookie(DEX_ON_SLACK_MODAL_COOKIE);
}
