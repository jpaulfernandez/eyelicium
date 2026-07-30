import type { Metadata } from 'next';
import { DM_Serif_Display, Inter } from 'next/font/google';
import type { ReactNode } from 'react';

import './globals.css';

const dmSerifDisplay = DM_Serif_Display({
  subsets: ['latin'],
  weight: ['400'],
  variable: '--font-display',
});

const inter = Inter({
  subsets: ['latin'],
  weight: ['400', '500', '600', '700'],
  variable: '--font-body',
});

export const metadata: Metadata = {
  title: 'Eyelicium choice study',
  description:
    'An anonymous first-choice study of which YouTube thumbnails catch attention on desktop and mobile.',
  robots: {
    index: false,
    follow: false,
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${dmSerifDisplay.variable} ${inter.variable}`}>
      <body>
        <header className="site-header">
          <div className="site-header-inner">
            <a href="/" className="wordmark" aria-label="Eyelicium study home">
              <svg
                className="wordmark-mark"
                width="34"
                height="34"
                viewBox="0 0 48 48"
                fill="none"
                aria-hidden="true"
              >
                <path
                  className="wordmark-lure"
                  d="M33.6 7.8c-7.2 0-10.2 4.8-8.6 11.6"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                />
                <circle className="wordmark-light" cx="34.5" cy="7.8" r="4.2" />
                <path
                  className="wordmark-eye"
                  d="M5.5 28c4.6-7.1 11-10.7 19.2-10.7 8.1 0 14.1 3.6 17.8 10.7-4.5 7.2-10.5 10.7-17.8 10.7C16.7 38.7 10.3 35.2 5.5 28Z"
                  fill="currentColor"
                />
                <circle className="wordmark-iris" cx="24.5" cy="28" r="7.5" />
                <circle className="wordmark-pupil" cx="24.5" cy="28" r="3.1" />
                <circle className="wordmark-glint" cx="27.1" cy="25.5" r="1.4" />
              </svg>
              <span>Eyelicium</span>
            </a>
            <span className="header-context">First-choice study</span>
          </div>
        </header>
        <main className="app-main">{children}</main>
      </body>
    </html>
  );
}
