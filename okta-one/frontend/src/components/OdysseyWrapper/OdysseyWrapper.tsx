'use client';

import { FC, PropsWithChildren } from 'react';
import dynamic from 'next/dynamic';

const OdysseyProvider = dynamic(
  () => import('@okta/odyssey-react-mui').then((mod) => mod.OdysseyProvider),
  { ssr: false }
);

export const OdysseyWrapper: FC<PropsWithChildren> = ({ children }) => (
  <OdysseyProvider>{children}</OdysseyProvider>
);
