'use client';

import { useEffect, useState } from 'react';
import { Box } from '@okta/odyssey-react-mui';
import { HalloweenBackground } from '@/components/HalloweenBackground/HalloweenBackground';
import { InitialPromptForm } from '@/components/InitialPromptForm/InitialPromptForm';
import { FOCUS_COMPOSER_EVENT } from '@/components/UserInput/UserInput';
import { ConversationMaxWidth } from '@/tokens';

const costumes: readonly HalloweenDexCostume[] = ['witch', 'ghost', 'pumpkin'];

// Never repeats `previous`, so New Chat always swaps the costume.
const pickCostume = (previous?: HalloweenDexCostume): HalloweenDexCostume => {
  const choices = costumes.filter((item) => item !== previous);
  return choices[Math.floor(Math.random() * choices.length)];
};

/** Shared by the product landing view and its Halloween Storybook variant. */
export function HalloweenLanding({ onSubmit }: { onSubmit: PromptHandler }) {
  // This only mounts after the season check runs on the client, so a random
  // initial value can't cause a hydration mismatch.
  const [costume, setCostume] = useState(() => pickCostume());
  const [chatStart, setChatStart] = useState(0);

  useEffect(() => {
    const newChat = () => {
      setCostume(pickCostume);
      setChatStart((count) => count + 1);
    };
    window.addEventListener(FOCUS_COMPOSER_EVENT, newChat);
    return () => window.removeEventListener(FOCUS_COMPOSER_EVENT, newChat);
  }, []);

  return (
    <Box
      sx={{
        width: '100%',
        maxWidth: ConversationMaxWidth,
        minHeight: 680,
        paddingBlock: { xs: '32px', sm: '80px' },
      }}
    >
      <HalloweenBackground key={chatStart} />
      <Box
        sx={{
          marginTop: { xs: '40px', sm: '88px' },
          '& h1': {
            fontSize: { xs: '24px', sm: '32px' },
            lineHeight: 1.2,
            backgroundImage: 'linear-gradient(90deg, #796ac4, #a55132)',
            backgroundClip: 'text',
            color: 'transparent',
          },
        }}
      >
        <InitialPromptForm
          greeting="Happy Halloween"
          dexVariant={costume}
          onSubmit={onSubmit}
        />
      </Box>
    </Box>
  );
}
