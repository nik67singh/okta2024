import { Box } from "@okta/odyssey-react-mui";

import { sidebarLayoutStyles } from "../index.styles";

export function ProfileAvatar({ initials }: { initials: string }) {
  return <Box sx={sidebarLayoutStyles.profileAvatar}>{initials}</Box>;
}
