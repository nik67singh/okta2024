/**
 * /slack/connected
 *
 * Landing page after the Slack → Okta account link completes.
 *
 * Exists because the OAuth callback forces `redirect_url` to be same-origin, so a
 * Slack deep link cannot be used as the post-login destination; the button has to
 * live on a page we serve.
 *
 * Client component: Odyssey components use React context, which a server component
 * cannot provide.
 */
'use client';

import { SlackConnected } from '@/components';
import { getSlackAppRedirectUrl } from '@/lib/slack';

export default function SlackConnectedPage() {
  const handleReturnToSlack = () => {
    window.location.href = getSlackAppRedirectUrl();
  };

  return <SlackConnected returnToSlackHandler={handleReturnToSlack} />;
}
