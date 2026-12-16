import { Box } from "@okta/odyssey-react-mui";

import { sidebarLayoutStyles } from "../index.styles";

export function StudioLogo() {
  return (
    <Box
      id="studio-side-nav-brand"
      sx={sidebarLayoutStyles.logo}
      testId="studio-side-nav-brand"
    >
      <img
        alt=""
        data-se="studio-side-nav-brand-image"
        src="/branding/okta-branding.svg"
      />
    </Box>
  );
}
