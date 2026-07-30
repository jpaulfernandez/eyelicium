'use client';

import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Images,
  LockKeyhole,
  ScanSearch,
} from 'lucide-react';
import { AttentionReadiness } from '../components/attention/AttentionReadiness';
import { PairDemoSample } from '../components/DemoSamples';
import { ImageInput } from '../components/ImageInput';
import {
  analyseThumbnailV5,
  compareAttention,
  type AttentionCompareResponse,
  type V5AnalysisResponse,
  type V5FrameworkCriterion,
} from '../lib/api';
import { demoImageFile, PAIR_DEMO_SAMPLE } from '../lib/demoSamples';
import { V5_CATEGORIES, V5_PLAIN_CHECK_LABELS } from '../lib/v5';

type ViewState = 'form' | 'loading' | 'result' | 'error';

function scoreOf(check: V5FrameworkCriterion | undefined): number | null {
  return typeof check?.score === 'number' && Number.isFinite(check.score)
    ? check.score
    : null;
}

function plainDifference(
  label: string,
  scoreA: number,
  scoreB: number,
): string {
  const difference = Math.abs(scoreA - scoreB);
  if (difference < 5) return `The two drafts look very similar on ${label.toLowerCase()}.`;
  const lead = scoreA > scoreB ? 'A' : 'B';
  return `${lead} shows more of the ${label.toLowerCase()} signal measured by this check.`;
}

function ComparisonResult({
  results,
  previews,
  onReset,
  attentionResult,
  attentionError,
}: {
  results: [V5AnalysisResponse, V5AnalysisResponse];
  previews: [string, string];
  onReset: () => void;
  attentionResult: AttentionCompareResponse | null;
  attentionError: string | null;
}) {
  const [resultA, resultB] = results;
  const differences = resultA.report.checks
    .map((checkA) => {
      const checkB = resultB.report.checks.find((check) => check.key === checkA.key);
      const scoreA = scoreOf(checkA);
      const scoreB = scoreOf(checkB);
      if (scoreA === null || scoreB === null) return null;
      return {
        key: checkA.key,
        label: V5_PLAIN_CHECK_LABELS[checkA.key] ?? checkA.label,
        scoreA,
        scoreB,
        spread: Math.abs(scoreA - scoreB),
      };
    })
    .filter((row): row is NonNullable<typeof row> => Boolean(row))
    .sort((a, b) => b.spread - a.spread)
    .slice(0, 4);

  return (
    <div className="this-that-results">
      <div className="result-toolbar">
        <button className="btn btn-secondary" type="button" onClick={onReset}>
          <ArrowLeft aria-hidden="true" size={16} />
          Compare another pair
        </button>
        <span className="data-note">Same title and category for both drafts</span>
      </div>

      <header className="pair-verdict">
        <span className="eyebrow">This or that</span>
        <h1>Here is where the two drafts feel different</h1>
        <p>
          The first section shows the early attention model&apos;s lean. The
          sections after it compare the fixed design checks.
        </p>
      </header>

      <AttentionReadiness
        comparison
        comparisonResult={attentionResult}
        error={attentionError}
      />

      <section className="pair-images" aria-labelledby="pair-images-title">
        <div className="v5-section-heading">
          <div>
            <span className="eyebrow">Side by side</span>
            <h2 id="pair-images-title">Look at both at feed size</h2>
          </div>
          <p>Keep the question simple: what changed, and was that change intentional?</p>
        </div>
        <div className="pair-image-grid">
          {previews.map((preview, index) => (
            <figure key={preview}>
              {/* Local object URLs cannot use next/image. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={preview} alt={`Thumbnail ${index === 0 ? 'A' : 'B'}`} />
              <figcaption>
                <strong>{index === 0 ? 'A' : 'B'}</strong>
                <span>{index === 0 ? resultA.summary.headline : resultB.summary.headline}</span>
              </figcaption>
            </figure>
          ))}
        </div>
      </section>

      <section className="pair-differences" aria-labelledby="pair-differences-title">
        <div className="v5-section-heading">
          <div>
            <span className="eyebrow">Biggest differences</span>
            <h2 id="pair-differences-title">What changed between A and B</h2>
          </div>
          <p>Further right means the draft shows more of that particular design signal.</p>
        </div>

        {differences.length > 0 ? (
          <ol>
            {differences.map((row) => (
              <li key={row.key}>
                <div>
                  <strong>{row.label}</strong>
                  <p>{plainDifference(row.label, row.scoreA, row.scoreB)}</p>
                </div>
                <div
                  className="pair-rail"
                  role="img"
                  aria-label={`${row.label}: A sits at ${Math.round(row.scoreA)} out of 100 and B sits at ${Math.round(row.scoreB)} out of 100.`}
                >
                  <span className="pair-rail-line" aria-hidden="true" />
                  <i className="pair-marker marker-a" style={{ left: `${row.scoreA}%` }}>
                    A
                  </i>
                  <i className="pair-marker marker-b" style={{ left: `${row.scoreB}%` }}>
                    B
                  </i>
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p className="v5-track-empty">
            There were not enough shared checks for a fair side-by-side read.
          </p>
        )}
      </section>

      <section className="pair-next-steps" aria-labelledby="pair-next-title">
        <div className="v5-section-heading">
          <div>
            <span className="eyebrow">What to try next</span>
            <h2 id="pair-next-title">Make one deliberate change at a time</h2>
          </div>
        </div>
        <div>
          <article>
            <span>A</span>
            <ul>
              {resultA.report.observations.slice(0, 2).map((item) => (
                <li key={item.criterion}>
                  <strong>{item.title}</strong>
                  <p>{item.direction}</p>
                </li>
              ))}
            </ul>
          </article>
          <article>
            <span>B</span>
            <ul>
              {resultB.report.observations.slice(0, 2).map((item) => (
                <li key={item.criterion}>
                  <strong>{item.title}</strong>
                  <p>{item.direction}</p>
                </li>
              ))}
            </ul>
          </article>
        </div>
      </section>
    </div>
  );
}

export function ThisOrThatClient() {
  const [fileA, setFileA] = useState<File | null>(null);
  const [fileB, setFileB] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('general');
  const [state, setState] = useState<ViewState>('form');
  const [results, setResults] = useState<[V5AnalysisResponse, V5AnalysisResponse] | null>(null);
  const [attentionResult, setAttentionResult] =
    useState<AttentionCompareResponse | null>(null);
  const [attentionError, setAttentionError] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [sampleLoading, setSampleLoading] = useState(false);

  const previews = useMemo(() => {
    if (!fileA || !fileB) return null;
    return [URL.createObjectURL(fileA), URL.createObjectURL(fileB)] as [string, string];
  }, [fileA, fileB]);

  useEffect(
    () => () => {
      previews?.forEach((preview) => URL.revokeObjectURL(preview));
    },
    [previews],
  );

  const ready = Boolean(fileA && fileB && title.trim());

  const runComparison = async ({
    imageA,
    imageB,
    videoTitle,
    videoCategory,
  }: {
    imageA: File;
    imageB: File;
    videoTitle: string;
    videoCategory: string;
  }) => {
    setState('loading');
    setError('');
    setAttentionError(null);
    try {
      const [pair, attention] = await Promise.all([
        Promise.all([
          analyseThumbnailV5({
            image: imageA,
            title: videoTitle,
            category: videoCategory,
          }),
          analyseThumbnailV5({
            image: imageB,
            title: videoTitle,
            category: videoCategory,
          }),
        ]),
        compareAttention({
          imageA,
          imageB,
          category: videoCategory,
        })
          .then((score) => ({ score, error: null }))
          .catch((cause) => ({
            score: null,
            error:
              cause instanceof Error
                ? cause.message
                : 'The first-look attention comparison could not run right now.',
          })),
      ]);
      setResults(pair);
      setAttentionResult(attention.score);
      setAttentionError(attention.error);
      setState('result');
      window.scrollTo({ top: 0, behavior: 'auto' });
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : 'The comparison could not be completed. Both images are ready to retry.',
      );
      setState('error');
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!fileA || !fileB || !ready) return;
    await runComparison({
      imageA: fileA,
      imageB: fileB,
      videoTitle: title.trim(),
      videoCategory: category,
    });
  };

  const runSamplePair = async () => {
    setSampleLoading(true);
    setError('');
    try {
      const [sampleA, sampleB] = await Promise.all([
        demoImageFile(PAIR_DEMO_SAMPLE.a, 'eyelicium-sample-a'),
        demoImageFile(PAIR_DEMO_SAMPLE.b, 'eyelicium-sample-b'),
      ]);
      setFileA(sampleA);
      setFileB(sampleB);
      setTitle(PAIR_DEMO_SAMPLE.title);
      setCategory(PAIR_DEMO_SAMPLE.category);
      await runComparison({
        imageA: sampleA,
        imageB: sampleB,
        videoTitle: PAIR_DEMO_SAMPLE.title,
        videoCategory: PAIR_DEMO_SAMPLE.category,
      });
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : 'The sample pair could not be loaded right now.',
      );
      setState('error');
    } finally {
      setSampleLoading(false);
    }
  };

  const reset = () => {
    setResults(null);
    setAttentionResult(null);
    setAttentionError(null);
    setState('form');
    setError('');
    window.scrollTo({ top: 0, behavior: 'auto' });
  };

  if (state === 'result' && results && previews) {
    return (
      <ComparisonResult
        results={results}
        previews={previews}
        onReset={reset}
        attentionResult={attentionResult}
        attentionError={attentionError}
      />
    );
  }

  return (
    <div className="this-that-workbench">
      {(state === 'form' || state === 'error') && (
        <form className="this-that-form" onSubmit={handleSubmit}>
          <div className="pair-form-intro">
            <Images aria-hidden="true" />
            <div>
              <h2>Compare two drafts under the same idea</h2>
              <p>
                Use one title and one category so the image differences are easier
                to interpret.
              </p>
            </div>
          </div>

          <PairDemoSample onChoose={runSamplePair} loading={sampleLoading} />

          <div className="pair-input-grid">
            <fieldset>
              <legend><span>A</span> First draft</legend>
              <ImageInput
                label="Thumbnail A"
                onImageChange={setFileA}
                selectedFile={fileA}
              />
            </fieldset>
            <div className="pair-or" aria-hidden="true">or</div>
            <fieldset>
              <legend><span>B</span> Second draft</legend>
              <ImageInput
                label="Thumbnail B"
                onImageChange={setFileB}
                selectedFile={fileB}
              />
            </fieldset>
          </div>

          <section className="pair-context" aria-labelledby="pair-context-title">
            <div>
              <span className="v5-step-number">02</span>
              <div>
                <h3 id="pair-context-title">Keep the publishing context the same</h3>
                <p>This makes the comparison about the images, not two different video ideas.</p>
              </div>
            </div>
            <div className="pair-context-fields">
              <div className="field">
                <label htmlFor="pair-title">Video title</label>
                <input
                  id="pair-title"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  maxLength={100}
                  placeholder="The title both drafts would use"
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="pair-category">
                  Category <span className="optional">optional</span>
                </label>
                <select
                  id="pair-category"
                  value={category}
                  onChange={(event) => setCategory(event.target.value)}
                >
                  {V5_CATEGORIES.map((option) => (
                    <option value={option.value} key={option.value}>
                      {option.value === 'general' ? 'Not sure yet' : option.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </section>

          {state === 'error' && (
            <div className="error-panel" role="alert">
              <AlertCircle aria-hidden="true" size={18} />
              <div>
                <strong>The comparison stopped before a result was created</strong>
                <p>{error}</p>
              </div>
            </div>
          )}

          <div className="v5-submit-row">
            <button className="btn btn-primary" type="submit" disabled={!ready}>
              <ScanSearch aria-hidden="true" size={18} />
              Compare A and B
              <ArrowRight aria-hidden="true" size={16} />
            </button>
            <p>
              <LockKeyhole aria-hidden="true" size={15} />
              Your images are checked for this comparison and are not retained.
            </p>
          </div>
        </form>
      )}

      {state === 'loading' && (
        <div className="v5-review-loading" role="status" aria-live="polite">
          <div className="v5-loading-copy">
            <span className="eyebrow">Comparing A and B</span>
            <h2>Looking for the differences that matter</h2>
            <p>
              Checking readability, focus, busyness, title fit, and how each draft
              sits beside similar videos.
            </p>
          </div>
          <div className="v5-loading-skeleton" aria-hidden="true">
            <span />
            <div><i /><i /><i /></div>
          </div>
        </div>
      )}
    </div>
  );
}
