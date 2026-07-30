import type { Metadata } from 'next';
import Link from 'next/link';
import React from 'react';
import { ArrowLeft, GitCompareArrows } from 'lucide-react';
import { ThisOrThatClient } from '../ThisOrThatClient';

export const metadata: Metadata = {
  title: 'Compare two thumbnails A/B | Eyelicium',
  description:
    'Compare two YouTube thumbnail drafts under one title with first-look attention and design evidence.',
  alternates: {
    canonical: '/ab-test',
  },
};

export default function AbTestPage() {
  return (
    <div className="ab-test-page">
      <Link href="/" className="report-back">
        <ArrowLeft aria-hidden="true" size={16} />
        Review one thumbnail instead
      </Link>
      <header className="ab-page-hero">
        <GitCompareArrows aria-hidden="true" size={28} />
        <div>
          <span className="eyebrow">A/B thumbnail comparison</span>
          <h1>Same idea. Two visual hooks.</h1>
          <p>
            Keep the title and category fixed, then compare what each image
            makes easier to notice, understand, and remember.
          </p>
        </div>
      </header>
      <ThisOrThatClient />
    </div>
  );
}
