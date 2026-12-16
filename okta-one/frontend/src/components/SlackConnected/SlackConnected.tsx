'use client';

import { FC } from 'react';
import { Box, Button, Heading1, Paragraph } from '@okta/odyssey-react-mui';
import Image from 'next/image';
import dexAndSlack from '@/assets/dex-and-slack.png';
import { styles, imageStyles } from './SlackConnected.styles';

export namespace SlackConnected {
  export interface Props {
    returnToSlackHandler: () => void;
  }
}

export const SlackConnected: FC<SlackConnected.Props> = ({
  returnToSlackHandler,
}) => (
  <Box component="main" sx={styles.root}>
    <Image
      src={dexAndSlack}
      alt=""
      aria-hidden={true}
      width={232}
      height={88}
      style={imageStyles.hero}
    />
    <Box>
      <Heading1>Dex is connected with Slack</Heading1>
      <Paragraph color="textSecondary">
        Dex is ready to use in Slack.
        <br />
        Return to your conversation to keep going.
      </Paragraph>
    </Box>
    <Button
      label="Return to Slack"
      variant="primary"
      onClick={returnToSlackHandler}
    />
  </Box>
);
