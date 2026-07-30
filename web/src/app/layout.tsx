import './globals.css';
import { DM_Serif_Display, Inter, JetBrains_Mono } from 'next/font/google';
import { ReactNode } from 'react';
import type { Metadata } from 'next';
import Script from 'next/script';
import { Nav } from '../components/Nav';
import { Footer } from '../components/Footer';
import {
  absoluteUrl,
  CREATOR,
  SITE_DESCRIPTION,
  SITE_NAME,
  SITE_URL,
} from '../lib/site';
import { ReportProvider } from './report/ReportContext';

const dmSerifDisplay = DM_Serif_Display({
  weight: ['400'],
  subsets: ['latin'],
  variable: '--font-display',
});

const inter = Inter({
  weight: ['400', '500', '600'],
  subsets: ['latin'],
  variable: '--font-body',
});

const jetBrainsMono = JetBrains_Mono({
  weight: ['400'],
  subsets: ['latin'],
  variable: '--font-data',
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  applicationName: SITE_NAME,
  title: 'Eyelicium | See what catches the eye',
  description: SITE_DESCRIPTION,
  authors: [
    {
      name: CREATOR.name,
      url: CREATOR.website,
    },
  ],
  creator: CREATOR.name,
  publisher: CREATOR.affiliation,
  category: 'YouTube thumbnail research and design',
  keywords: [
    'YouTube thumbnail analyzer',
    'thumbnail design',
    'thumbnail A/B comparison',
    'visual attention',
    'saliency',
    'YouTube research',
  ],
  alternates: {
    canonical: '/',
  },
  icons: {
    icon: '/icon.svg',
    shortcut: '/icon.svg',
    apple: '/icon.svg',
  },
  manifest: '/manifest.webmanifest',
  robots: {
    index: true,
    follow: true,
    googleBot: {
      index: true,
      follow: true,
      'max-image-preview': 'large',
      'max-snippet': -1,
      'max-video-preview': -1,
    },
  },
  openGraph: {
    title: 'Eyelicium | See what catches the eye',
    description:
      'A candid thumbnail review built from human first-choice research and visual evidence.',
    type: 'website',
    url: SITE_URL,
    siteName: SITE_NAME,
    images: [
      {
        url: '/og-eyelicium.png',
        width: 1200,
        height: 628,
        alt: 'Wine, green, and yellow mobile and desktop thumbnail grids arranged on a tactile research desk',
      },
    ],
  },
  twitter: {
    card: 'summary_large_image',
    title: 'Eyelicium | See what catches the eye',
    description:
      'A candid thumbnail review built from human first-choice research and visual evidence.',
    images: ['/og-eyelicium.png'],
  },
};

export default function RootLayout({ children }: { children: ReactNode }) {
  const structuredData = {
    '@context': 'https://schema.org',
    '@graph': [
      {
        '@type': 'Person',
        '@id': absoluteUrl('/#jan-paul-fernandez'),
        name: CREATOR.name,
        email: `mailto:${CREATOR.email}`,
        url: CREATOR.website,
        sameAs: [CREATOR.instagram],
        affiliation: {
          '@id': absoluteUrl('/#aim'),
        },
      },
      {
        '@type': 'Organization',
        '@id': absoluteUrl('/#aim'),
        name: CREATOR.affiliation,
      },
      {
        '@type': 'WebSite',
        '@id': absoluteUrl('/#website'),
        name: SITE_NAME,
        url: SITE_URL,
        description: SITE_DESCRIPTION,
        creator: {
          '@id': absoluteUrl('/#jan-paul-fernandez'),
        },
        publisher: {
          '@id': absoluteUrl('/#aim'),
        },
      },
      {
        '@type': 'SoftwareApplication',
        '@id': absoluteUrl('/#application'),
        name: SITE_NAME,
        url: SITE_URL,
        description: SITE_DESCRIPTION,
        applicationCategory: 'MultimediaApplication',
        operatingSystem: 'Any',
        isAccessibleForFree: true,
        author: {
          '@id': absoluteUrl('/#jan-paul-fernandez'),
        },
        featureList: [
          'Feed-sized desktop and mobile thumbnail previews',
          'Visual attention and saliency annotations',
          'Research-informed design checks',
          'A/B thumbnail comparison',
          'Optional public channel comparison',
        ],
      },
    ],
  };

  return (
    <html lang="en" className={`${dmSerifDisplay.variable} ${inter.variable} ${jetBrainsMono.variable}`}>
      <body>
        <Script
          src="https://www.googletagmanager.com/gtag/js?id=G-XX6RZN1T72"
          strategy="afterInteractive"
        />
        <Script id="ga4-init" strategy="afterInteractive">
          {`
            window.dataLayer = window.dataLayer || [];
            function gtag(){dataLayer.push(arguments);}
            gtag('js', new Date());
            gtag('config', 'G-XX6RZN1T72');
          `}
        </Script>
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify(structuredData).replace(/</g, '\\u003c'),
          }}
        />
        <ReportProvider>
          <Nav />
          <main className="container page">{children}</main>
          <Footer />
        </ReportProvider>
      </body>
    </html>
  );
}
