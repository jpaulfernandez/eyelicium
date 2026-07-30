import type { Metadata } from 'next';
import React from 'react';
import { ScoreClient } from './ScoreClient';

export const metadata: Metadata = {
  title: 'Check your thumbnail before you publish | Eyelicium',
  description:
    'Review a thumbnail against a research-informed framework and category reference without treating the result as a promise of clicks or views.',
  alternates: {
    canonical: '/',
  },
  robots: {
    index: false,
    follow: true,
  },
};

export default function ScorePage() {
  return <ScoreClient />;
}
