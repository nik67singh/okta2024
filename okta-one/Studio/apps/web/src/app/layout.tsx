/* eslint-disable react-refresh/only-export-components */
import React from "react";
import type { Metadata } from "next";
import "./globals.css";
import { Inter } from "next/font/google";
import { SessionProvider } from "next-auth/react";
import { NuqsAdapter } from "nuqs/adapters/next/app";
import { NextIntlClientProvider } from "next-intl";
import OdysseyAppProvider from "@/providers/OdysseyAppProvider";
import { ReactQueryProvider } from "@/providers/ReactQueryProvider";
import { DEFAULT_LOCALE, nextIntlMessages } from "@/locales";
import { DocumentLanguage } from "@/components/DocumentLanguage";

const inter = Inter({
  subsets: ["latin"],
  preload: true,
  display: "swap",
});

export const metadata: Metadata = {
  title: "AI Studio",
  description: "Okta One Studio - Coworker Builder Platform",
};

export default function Layout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang={DEFAULT_LOCALE}>
      <body className={inter.className}>
        <DocumentLanguage />
        <SessionProvider>
          <NuqsAdapter>
            <ReactQueryProvider>
              <NextIntlClientProvider
                locale={DEFAULT_LOCALE}
                messages={nextIntlMessages}
              >
                <OdysseyAppProvider>
                  <main>
                    <div style={{ minHeight: "100vh" }}>{children}</div>
                  </main>
                </OdysseyAppProvider>
              </NextIntlClientProvider>
            </ReactQueryProvider>
          </NuqsAdapter>
        </SessionProvider>
      </body>
    </html>
  );
}
