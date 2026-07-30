'use client';

import { useRouter } from 'next/navigation';
import React, { useState } from 'react';
import { AlertCircle, ImagePlus, LockKeyhole, ScanSearch } from 'lucide-react';
import { SingleDemoSamples } from '../../components/DemoSamples';
import { ImageInput } from '../../components/ImageInput';
import {
  analyseThumbnailV5,
  scoreAttention,
} from '../../lib/api';
import {
  demoImageFile,
  type DemoThumbnail,
} from '../../lib/demoSamples';
import { V5_CATEGORIES } from '../../lib/v5';
import { useReportSession } from '../report/ReportContext';

type ViewState = 'form' | 'loading' | 'error';

export function ScoreClient() {
  const router = useRouter();
  const { setSession } = useReportSession();
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('general');
  const [channel, setChannel] = useState('');
  const [state, setState] = useState<ViewState>('form');
  const [error, setError] = useState('');
  const [sampleLoading, setSampleLoading] = useState<string | null>(null);

  const ready = Boolean(file && title.trim());

  const runReview = async ({
    image,
    videoTitle,
    videoCategory,
    requestedChannel,
  }: {
    image: File;
    videoTitle: string;
    videoCategory: string;
    requestedChannel: string;
  }) => {
    setState('loading');
    setError('');
    try {
      const [analysis, attention] = await Promise.all([
        analyseThumbnailV5({
          image,
          title: videoTitle,
          category: videoCategory,
        }),
        scoreAttention({ image, category: videoCategory })
          .then((score) => ({ score, error: null }))
          .catch((cause) => ({
            score: null,
            error:
              cause instanceof Error
                ? cause.message
                : 'The first-look attention test could not run right now.',
          })),
      ]);
      setSession({
        file: image,
        title: videoTitle,
        category: videoCategory,
        result: analysis,
        attentionResult: attention.score,
        attentionError: attention.error,
        requestedChannel,
        channelContext: null,
        channelError: null,
      });
      router.push('/report');
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : 'The review could not be completed. Your image is still ready to retry.',
      );
      setState('error');
    }
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!file || !ready) return;
    await runReview({
      image: file,
      videoTitle: title.trim(),
      videoCategory: category,
      requestedChannel: channel.trim(),
    });
  };

  const runSample = async (sample: DemoThumbnail) => {
    setSampleLoading(sample.id);
    setError('');
    try {
      const sampleFile = await demoImageFile(
        sample.src,
        `eyelicium-${sample.id}`,
      );
      setFile(sampleFile);
      setTitle(sample.title);
      setCategory(sample.category);
      setChannel('');
      await runReview({
        image: sampleFile,
        videoTitle: sample.title,
        videoCategory: sample.category,
        requestedChannel: '',
      });
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : 'The sample could not be loaded right now.',
      );
      setState('error');
    } finally {
      setSampleLoading(null);
    }
  };

  return (
    <div className="v5-score-page">
      {(state === 'form' || state === 'error') && (
        <form className="v5-review-form" onSubmit={handleSubmit}>
          <section className="v5-form-step" aria-labelledby="upload-step-title">
            <div className="v5-step-content">
              <div className="v5-form-heading">
                <ImagePlus aria-hidden="true" size={20} />
                <div>
                  <h2 id="upload-step-title">Add your thumbnail</h2>
                  <p>Use the final crop whenever possible. Your image is not saved.</p>
                </div>
              </div>
              <ImageInput
                label="Thumbnail image"
                onImageChange={setFile}
                selectedFile={file}
              />
              <SingleDemoSamples
                onChoose={runSample}
                loadingId={sampleLoading}
              />
            </div>
          </section>

          <section className="v5-form-step" aria-labelledby="context-step-title">
            <div className="v5-step-content">
              <div className="v5-form-heading">
                <ScanSearch aria-hidden="true" size={20} />
                <div>
                  <h2 id="context-step-title">Tell us where it belongs</h2>
                  <p>
                    The title is required. Your channel and category help us make
                    fairer comparisons.
                  </p>
                </div>
              </div>
              <div className="field">
                <label htmlFor="v5-title">Video title</label>
                <input
                  id="v5-title"
                  value={title}
                  onChange={(event) => setTitle(event.target.value)}
                  maxLength={100}
                  placeholder="The title this thumbnail will accompany"
                  required
                />
                <p className="field-hint">
                  We use this to check whether the picture adds something useful.
                </p>
              </div>
              <div className="v5-context-fields">
                <div className="field">
                  <label htmlFor="v5-channel">
                    YouTube channel <span className="optional">optional</span>
                  </label>
                  <input
                    id="v5-channel"
                    value={channel}
                    onChange={(event) => setChannel(event.target.value)}
                    placeholder="@yourchannel or a channel link"
                    autoComplete="off"
                  />
                  <p className="field-hint">
                    Add this to see whether the draft feels familiar for your channel.
                  </p>
                </div>
                <div className="field">
                  <label htmlFor="v5-category">
                    Category <span className="optional">optional</span>
                  </label>
                  <select
                    id="v5-category"
                    value={category}
                    onChange={(event) => setCategory(event.target.value)}
                  >
                    {V5_CATEGORIES.map((option) => (
                      <option value={option.value} key={option.value}>
                        {option.value === 'general' ? 'Not sure yet' : option.label}
                      </option>
                    ))}
                  </select>
                  <p className="field-hint">
                    Choose one to compare with similar videos, or leave it as not sure.
                  </p>
                </div>
              </div>
            </div>
          </section>

          {state === 'error' && (
            <div className="error-panel" role="alert">
              <AlertCircle aria-hidden="true" size={18} />
              <div>
                <strong>The review stopped before a result was created</strong>
                <p>{error}</p>
              </div>
            </div>
          )}

          <div className="v5-submit-row">
            <button className="btn btn-primary" type="submit" disabled={!ready}>
              <ScanSearch aria-hidden="true" size={18} />
              Show me the report
            </button>
            <p>
              <LockKeyhole aria-hidden="true" size={15} />
              Your image is checked for this report and is not retained.
            </p>
          </div>
        </form>
      )}

      {state === 'loading' && (
        <div className="v5-review-loading" role="status" aria-live="polite">
          <div className="v5-loading-copy">
            <span className="eyebrow">Review in progress</span>
            <h2>Reviewing your thumbnail</h2>
            <p>
              Checking how it reads at feed size, what stands out first, whether
              the picture adds to the title, and how it sits beside similar videos.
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
