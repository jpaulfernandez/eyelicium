'use client';

import React from 'react';
import { ArrowRight, Images, Play } from 'lucide-react';
import {
  PAIR_DEMO_SAMPLE,
  SINGLE_DEMO_SAMPLES,
  type DemoThumbnail,
} from '../lib/demoSamples';

export function SingleDemoSamples({
  onChoose,
  loadingId,
}: {
  onChoose: (sample: DemoThumbnail) => void;
  loadingId: string | null;
}) {
  return (
    <section className="demo-samples" aria-labelledby="demo-samples-title">
      <header>
        <Images aria-hidden="true" size={18} />
        <div>
          <strong id="demo-samples-title">No thumbnail yet?</strong>
          <span>Run the full report with one of our study examples.</span>
        </div>
      </header>
      <div className="demo-sample-strip">
        {SINGLE_DEMO_SAMPLES.map((sample) => (
          <button
            type="button"
            key={sample.id}
            onClick={() => onChoose(sample)}
            disabled={loadingId !== null}
            aria-label={`Test with the ${sample.label} sample`}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={sample.src} alt="" />
            <span>
              <b>{sample.label}</b>
              <small>{sample.title}</small>
            </span>
            <i>
              <Play aria-hidden="true" size={11} />
              {loadingId === sample.id ? 'Loading' : 'Test'}
            </i>
          </button>
        ))}
      </div>
      <p>Sample results demonstrate the interface. They are not performance forecasts.</p>
    </section>
  );
}

export function PairDemoSample({
  onChoose,
  loading,
}: {
  onChoose: () => void;
  loading: boolean;
}) {
  return (
    <section className="demo-pair" aria-labelledby="demo-pair-title">
      <div className="demo-pair-images" aria-hidden="true">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={PAIR_DEMO_SAMPLE.a} alt="" />
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={PAIR_DEMO_SAMPLE.b} alt="" />
        <span>A</span>
        <span>B</span>
      </div>
      <div>
        <span className="eyebrow">Try before you upload</span>
        <h2 id="demo-pair-title">See how an A/B comparison works</h2>
        <p>
          We will run two technology examples under one title, then show where
          their attention and design readings differ.
        </p>
      </div>
      <button className="btn btn-secondary" type="button" onClick={onChoose} disabled={loading}>
        {loading ? 'Loading sample pair' : 'Run sample A/B'}
        <ArrowRight aria-hidden="true" size={16} />
      </button>
    </section>
  );
}
