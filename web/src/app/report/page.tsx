import type { Metadata } from 'next';
import React from 'react';
import { ReportClient } from './ReportClient';

export const metadata: Metadata = {
  title: 'Your thumbnail report | Eyelicium',
  description:
    'Your attention, design, category, and channel thumbnail results in one report.',
  robots: {
    index: false,
    follow: false,
  },
};

export default function ReportPage() {
  return <ReportClient />;
}
