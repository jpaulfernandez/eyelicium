'use client';

import React, { useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  ImageIcon,
  LoaderCircle,
} from 'lucide-react';
import { EvidenceLayer } from '../../../components/EvidenceLayer';
import { PredictionState } from '../../../components/PredictionState';
import { RubricPerformanceScatter } from '../../../components/RubricPerformanceScatter';
import { getProfileV2, V2ProfileResponse, V2ProfileUpload } from '../../../lib/api';

type SortMode = 'observed' | 'rubric';

function formatRatio(upload: V2ProfileUpload): string {
  const ratio = upload.observed_relative_performance?.ratio;
  return ratio === null || ratio === undefined ? 'Not graded' : `${ratio.toFixed(2)}× baseline`;
}

function formatStatus(status: string): string {
  return status.replaceAll('_', ' ');
}

export default function ChannelProfile() {
  const params = useParams<{ id: string }>();
  const channel = decodeURIComponent(params.id);
  const [profile, setProfile] = useState<V2ProfileResponse | null>(null);
  const [error, setError] = useState('');
  const [sortMode, setSortMode] = useState<SortMode>('observed');

  useEffect(() => {
    let cancelled = false;
    setError('');
    getProfileV2(channel)
      .then((data) => {
        if (!cancelled) setProfile(data);
      })
      .catch((cause) => {
        if (!cancelled) {
          setError(cause instanceof Error ? cause.message : 'Channel analysis failed.');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [channel]);

  const ordered = useMemo(() => {
    if (!profile) return [];
    return [...profile.uploads].sort((a, b) => {
      if (sortMode === 'rubric') {
        return (b.rubric?.score ?? -1) - (a.rubric?.score ?? -1);
      }
      return (
        (b.observed_relative_performance?.ratio ?? -1) -
        (a.observed_relative_performance?.ratio ?? -1)
      );
    });
  }, [profile, sortMode]);

  const channelTitle =
    typeof profile?.channel.title === 'string' ? profile.channel.title : channel;
  const scoreHref = `/score?channel=${encodeURIComponent(channel)}`;
  const compareHref = `/compare?channel=${encodeURIComponent(channel)}`;

  return (
    <div className="analysis-page analysis-page-wide">
      <header className="page-header channel-page-header">
        <div>
          <span className="eyebrow">Channel assessor</span>
          <h1>{channelTitle}</h1>
          <p className="lede">
            Two rankings answer two different questions: how uploads actually performed
            relative to prior channel history, and how their thumbnails score on the provisional
            design rubric.
          </p>
        </div>
        {profile && (
          <div className="channel-counts" aria-label="Profile coverage">
            <div><strong>{profile.counts.returned}</strong><span>uploads shown</span></div>
            <div><strong>{profile.counts.rubric_measured}</strong><span>rubric measured</span></div>
            <div><strong>{profile.counts.long_form}</strong><span>long-form found</span></div>
          </div>
        )}
      </header>

      {!profile && !error && (
        <div className="loading-panel" role="status" aria-live="polite">
          <LoaderCircle className="spin" aria-hidden="true" size={26} />
          <div>
            <strong>Building the 40-upload review desk</strong>
            <p>Reading long-form history, causal baselines, thumbnails, and rubric context.</p>
          </div>
        </div>
      )}

      {error && (
        <div className="error-panel error-panel-large" role="alert">
          <AlertCircle aria-hidden="true" size={20} />
          <div>
            <strong>Channel context is unavailable</strong>
            <p>{error}</p>
            <Link href="/">Try another channel</Link>
          </div>
        </div>
      )}

      {profile && (
        <div className="analysis-results">
          <section className="channel-lineup" aria-labelledby="lineup-title">
            <div className="section-heading split-heading">
              <div>
                <span className="eyebrow">Latest long-form uploads</span>
                <h2 id="lineup-title">Filmstrip and sortable review table</h2>
              </div>
              <div className="segmented" aria-label="Sort uploads">
                <button
                  type="button"
                  aria-pressed={sortMode === 'observed'}
                  onClick={() => setSortMode('observed')}
                >
                  Observed performance
                </button>
                <button
                  type="button"
                  aria-pressed={sortMode === 'rubric'}
                  onClick={() => setSortMode('rubric')}
                >
                  Design rubric
                </button>
              </div>
            </div>

            <div className="filmstrip" tabIndex={0} aria-label={`Uploads sorted by ${sortMode}`}>
              {ordered.map((upload, index) => (
                <a
                  href={upload.youtube_url}
                  target="_blank"
                  rel="noreferrer"
                  className="filmstrip-item"
                  key={upload.video_id}
                  aria-label={`${index + 1}. ${upload.title}`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={upload.thumbnail_url} alt="" />
                  <span>{index + 1}</span>
                </a>
              ))}
            </div>

            <div className="table-scroll" tabIndex={0} aria-label="Channel upload analysis">
              <table className="data-table upload-table">
                <thead>
                  <tr>
                    <th scope="col">Upload</th>
                    <th scope="col">Observed performance</th>
                    <th scope="col">Design rubric</th>
                    <th scope="col">Grade status</th>
                  </tr>
                </thead>
                <tbody>
                  {ordered.map((upload) => (
                    <tr key={upload.video_id}>
                      <td>
                        <a href={upload.youtube_url} target="_blank" rel="noreferrer">
                          {upload.title}
                        </a>
                        <small>{upload.published_at?.slice(0, 10) ?? 'Date unavailable'}</small>
                      </td>
                      <td>
                        <strong className="text-data">{formatRatio(upload)}</strong>
                        {upload.observed_relative_performance && (
                          <small>{formatStatus(upload.observed_relative_performance.class)}</small>
                        )}
                      </td>
                      <td>
                        <strong className="text-data">
                          {upload.rubric?.score === null || !upload.rubric
                            ? 'Withheld'
                            : `${upload.rubric.score.toFixed(0)} / 100`}
                        </strong>
                        <small>
                          {upload.rubric
                            ? `${Math.round(upload.rubric.score_coverage * 100)}% coverage`
                            : 'Thumbnail unavailable'}
                        </small>
                      </td>
                      <td><span className="status-label">{formatStatus(upload.grade_status)}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <EvidenceLayer
            tone="context"
            label="Observed performance"
            title="Rubric score versus causal-history relative performance"
            description="Each point needs a rubric score and at least 20 prior eligible uploads. The horizontal reference is 1.0 times the expected baseline."
            available={profile.uploads.some((upload) => Boolean(upload.observed_relative_performance))}
            source="Public views · previous 20 to 50 eligible uploads · minimum age 14 days"
          >
            <RubricPerformanceScatter uploads={profile.uploads} />
          </EvidenceLayer>

          <EvidenceLayer
            tone="rubric"
            label="Research-informed rubric"
            title="The design ranking is deliberately separate"
            description="Rubric bands use channel quartiles where coverage allows. A higher design score is not substituted for measured performance."
            available={profile.counts.rubric_measured > 0}
            source={`${profile.rubric.label} · niche: ${profile.niche}`}
          >
            <div className="context-summary-grid">
              <div>
                <strong>{profile.counts.rubric_measured}</strong>
                <span>thumbnails measured</span>
              </div>
              <div>
                <strong>{profile.channel_context.reference_uploads}</strong>
                <span>channel references</span>
              </div>
              <div>
                <strong>{profile.niche}</strong>
                <span>selected niche</span>
              </div>
            </div>
          </EvidenceLayer>

          <EvidenceLayer
            tone="prediction"
            label="Empirical prediction"
            title="Predicted lift for future uploads"
            description="Observed history remains visible even when the future-performance model is unavailable."
            available={profile.performance_prediction.available}
          >
            <PredictionState prediction={profile.performance_prediction} />
          </EvidenceLayer>

          <section className="channel-next-actions" aria-label="Continue analysis">
            <Link href={scoreHref}>
              <ImageIcon aria-hidden="true" />
              <span><strong>Diagnose a draft</strong><small>Use this channel as context</small></span>
              <ArrowRight aria-hidden="true" />
            </Link>
            <Link href={compareHref}>
              <BarChart3 aria-hidden="true" />
              <span><strong>Compare candidates</strong><small>Hold this channel and one title fixed</small></span>
              <ArrowRight aria-hidden="true" />
            </Link>
          </section>
        </div>
      )}
    </div>
  );
}
