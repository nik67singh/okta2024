import { CSSProperties } from 'react';

export const animationKeyframes = `
  @keyframes dex-blink {
    0%, 88%, 100% { transform: scaleY(1); }
    93% { transform: scaleY(0.05); }
    96% { transform: scaleY(1); }
  }

  @keyframes dex-look {
    0%, 10%   { transform: translateX(0); }
    20%, 40%  { transform: translateX(1px); }
    50%, 70%  { transform: translateX(-5px); }
    80%, 100% { transform: translateX(0); }
  }
`;

export const eyeBlinkStyle: CSSProperties = {
  transformBox: 'fill-box',
  transformOrigin: 'center',
  animation: 'dex-blink 3.5s ease-in-out infinite',
};

export const eyeLookStyle: CSSProperties = {
  animation: 'dex-look 5s ease-in-out infinite',
};
