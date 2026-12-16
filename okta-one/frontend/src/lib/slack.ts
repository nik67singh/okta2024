export function getSlackAppRedirectUrl(): string {
  return `https://slack.com/app_redirect?app=${process.env.NEXT_PUBLIC_SLACK_APP_ID}`;
}
