import { ReactNode } from 'react';
import type { Metadata } from 'next';

import { OdysseyWrapper } from '@/components/OdysseyWrapper/OdysseyWrapper';
import styles from './normalize.module.css';

export const metadata: Metadata = {
  title: 'Okta One',
  icons: { icon: '/favicon.svg' },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={styles.root}>
        <OdysseyWrapper>{children}</OdysseyWrapper>
      </body>
    </html>
  );
}
