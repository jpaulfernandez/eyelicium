import React from 'react';
import type { Metadata } from 'next';
import HomeClient from './HomeClient';

export const metadata: Metadata = {
  title: 'Review a thumbnail | Eyelicium',
  description:
    'Review one thumbnail or compare two drafts with clear design, channel, category, and first-look attention evidence.',
  alternates: {
    canonical: '/',
  },
};

export default function Home() {
  return <HomeClient />;
}
