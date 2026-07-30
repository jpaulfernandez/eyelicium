'use client';

import Link from 'next/link';
import React from 'react';
import {
  GitCompareArrows,
  ScanSearch,
} from 'lucide-react';
import { BrandMark } from '../components/BrandMark';
import { ScoreClient } from './score/ScoreClient';

export default function HomeClient() {
  return (
    <div className="app-workbench">
      <section className="eyelicium-workbench-intro" aria-labelledby="workbench-title">
        <div>
          <span className="eyebrow">Part eye, part lure</span>
          <h1 id="workbench-title">See what catches the eye before the scroll moves on.</h1>
          <p>
            Place your thumbnail in a real feed-sized context, inspect what pulls
            attention, and leave with a clearer next edit.
          </p>
        </div>
        <div className="workbench-lure" aria-hidden="true">
          <BrandMark size={168} />
          <span>first glance</span>
          <i />
          <span>visual promise</span>
        </div>
      </section>
      <nav className="workbench-mode" aria-label="Choose a thumbnail test">
        <Link href="/" aria-current="page">
          <ScanSearch aria-hidden="true" size={18} />
          <span>
            Review one thumbnail
            <small>Find what to keep and what to revisit</small>
          </span>
        </Link>
        <Link href="/ab-test">
          <GitCompareArrows aria-hidden="true" size={18} />
          <span>
            Compare A/B
            <small>Compare two drafts under one title</small>
          </span>
        </Link>
      </nav>

      <div className="workbench-panel">
        <ScoreClient />
      </div>
    </div>
  );
}
