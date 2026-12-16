import { Navigation } from './Navigation';

export const RECENTS = [
  { id: 'a1b2c3d4e5f6', label: 'Update Firewall Rules' },
  { id: 'g7h8i9j0k1l2', label: 'Suspicious Login Alert' },
  { id: 'm3n4o5p6q7r8', label: 'Malware Execution Detected' },
  { id: 's9t0u1v2w3x4', label: 'Quarterly IAM Audit' },
  { id: 'y5z6a7b8c9d0', label: 'Hardware Key Request' },
  { id: 'e1f2g3h4i5j6', label: 'Critical Vulnerability Patch' },
  { id: 'k7l8m9n0o1p2', label: 'User Onboarding' },
  { id: 'q3r4s5t6u7v8', label: 'Revoke Contractor Access' },
  { id: 'w9x0y1z2a3b4', label: 'SIEM Log Integration' },
  { id: 'c5d6e7f8g9h0', label: 'IR Playbook Update' },
  { id: 'i1j2k3l4m5n6', label: 'Phishing Campaign Review' },
  { id: 'o7p8q9r0s1t2', label: 'Badge Reader Repair' },
  { id: 'u3v4w5x6y7z8', label: 'Pen-Test Remediation' },
  { id: 'a9b0c1d2e3f4', label: 'SSL Certificate Renewal' },
  { id: 'g5h6i7j8k9l0', label: 'EDR Fleet Deployment' },
  { id: 'm1n2o3p4q5r6', label: 'Privacy Impact Assessment' },
  { id: 's7t8u9v0w1x2', label: 'DLP Leak Investigation' },
  { id: 'y3z4a5b6c7d8', label: 'Zero-Day Response' },
  { id: 'e9f0g1h2i3j4', label: 'SOC2 Compliance Audit' },
  { id: 'k5l6m7n8o9p0', label: 'Threat Intel Sync' },
];

export const SHARED_PROPS: Navigation.Props = {
  deleteHandler: (id: string) => alert(`Chat ${id} deleted`),
  recents: RECENTS,
  isLoading: false,
  user: {
    name: 'Oktanaut',
    sub: '',
    email: 'oktanaut@okta.com',
  },
  logoutHandler: () => alert('See you later!'),
  newChatHandler: () => alert('New chat started!'),
  searchHandler: () => alert('Search clicked!'),
  connectToolsHandler: () => alert('Connect tools clicked!'),
  myTicketsHandler: () => alert('My Tickets clicked!'),
  tryDexOnSlackHandler: () => alert('Try Dex on Slack clicked!'),
  connectedAppsCount: 1,
  totalAppsCount: 2,
  recentChatHandler: (id: string) => alert(`Chat ${id} clicked`),
};
