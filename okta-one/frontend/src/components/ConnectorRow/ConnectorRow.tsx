import { FC } from 'react';
import { Skeleton } from '@mui/material';
import {
  Box,
  Button,
  Heading5,
  Paragraph,
  Subordinate,
} from '@okta/odyssey-react-mui';
import Image, { StaticImageData } from 'next/image';
import serviceNowLogo from '@/assets/service-now-logo.png';
import workdayLogo from '@/assets/workday-logo.svg';
import { HueAccentTwo500, HueBlue500 } from '@okta/odyssey-design-tokens';
import { Badge } from '@/components/Badge';
import { Notification } from '@/components/Notification';
import { styles } from './ConnectorRow.styles';

const CONNECTOR_LOGOS: Partial<Record<Connector, StaticImageData>> = {
  servicenow: serviceNowLogo,
  workday: workdayLogo,
};

const PLACEHOLDER_LOGO_COLORS: Partial<Record<Connector, string>> = {
  google: HueBlue500,
  jira: HueAccentTwo500,
};

export namespace ConnectorRow {
  export interface Props {
    connectorId: Connector;
    name: string;
    description: string;
    isConnected: boolean;
    isComingSoon: boolean;
    isNew?: boolean;
    isConnecting: boolean;
    isLoading?: boolean;
    errorMessage?: string;
    onConnect: () => void;
  }
}

export const ConnectorRow: FC<ConnectorRow.Props> = ({
  connectorId,
  name,
  description,
  isConnected,
  isComingSoon,
  isNew = false,
  isConnecting,
  isLoading = false,
  errorMessage,
  onConnect,
}) => {
  if (isLoading) {
    return (
      <Box sx={styles.row}>
        <Skeleton
          variant="rounded"
          width={48}
          height={48}
          sx={styles.skeletonLogo}
        />
        <Box sx={styles.skeletonInfo}>
          <Skeleton variant="text" width="30%" />
          <Skeleton variant="text" width="60%" />
        </Box>
      </Box>
    );
  }

  const logo = CONNECTOR_LOGOS[connectorId];

  const logoElement = logo ? (
    <Image src={logo} alt="" aria-hidden width={48} height={48} />
  ) : (
    <Box
      sx={{
        ...styles.placeholderLogo,
        backgroundColor: PLACEHOLDER_LOGO_COLORS[connectorId],
      }}
      aria-hidden
    >
      {name.charAt(0).toUpperCase()}
    </Box>
  );

  const infoElement = (
    <Box sx={styles.info}>
      <Heading5>
        {name}
        {isNew ? (
          <Box component="span" sx={styles.badgeSlot}>
            <Badge text="New" />
          </Box>
        ) : null}
      </Heading5>
      <Subordinate variant="subordinate">{description}</Subordinate>
    </Box>
  );

  return (
    <Box sx={styles.wrapper}>
      <Box sx={styles.row}>
        {logoElement}
        {infoElement}
        <Box sx={styles.control}>
          {isComingSoon ? (
            <Paragraph>Coming soon</Paragraph>
          ) : isConnected ? (
            <Button variant="secondary" label="Connected" isDisabled />
          ) : (
            <Button
              variant="secondary"
              label="Connect"
              isDisabled={isConnecting}
              onClick={onConnect}
            />
          )}
        </Box>
      </Box>
      {errorMessage ? (
        <Notification type="error">{errorMessage}</Notification>
      ) : null}
    </Box>
  );
};
