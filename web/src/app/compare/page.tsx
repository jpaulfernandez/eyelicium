'use client';

import React, { Suspense, useEffect, useRef, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import {
  AlertCircle,
  ArrowLeft,
  Layers3,
  LoaderCircle,
  Plus,
  Trash2,
} from 'lucide-react';
import { CandidateHeatmap } from '../../components/CandidateHeatmap';
import { EvidenceLayer } from '../../components/EvidenceLayer';
import { ImageInput } from '../../components/ImageInput';
import { PredictionState } from '../../components/PredictionState';
import { RubricBars } from '../../components/RubricBars';
import { rankThumbnailsV2, V2RankingResponse } from '../../lib/api';

type ViewState = 'form' | 'loading' | 'result' | 'error';
interface CandidateDraft {
  file: File | null;
  preview: string | null;
}

const emptyDraft = (): CandidateDraft => ({ file: null, preview: null });

export default function ComparePage() {
  return (
    <Suspense fallback={null}>
      <ComparePageInner />
    </Suspense>
  );
}

function ComparePageInner() {
  const searchParams = useSearchParams();
  const [channel, setChannel] = useState('');
  const [title, setTitle] = useState('');
  const [niche, setNiche] = useState('');
  const [candidates, setCandidates] = useState<CandidateDraft[]>([emptyDraft(), emptyDraft()]);
  const [state, setState] = useState<ViewState>('form');
  const [result, setResult] = useState<V2RankingResponse | null>(null);
  const [error, setError] = useState('');
  const previewsRef = useRef<string[]>([]);

  useEffect(() => {
    const prefill = searchParams.get('channel');
    if (prefill) setChannel(prefill);
  }, [searchParams]);

  useEffect(() => {
    previewsRef.current = candidates.flatMap((candidate) =>
      candidate.preview ? [candidate.preview] : [],
    );
  }, [candidates]);

  useEffect(() => () => {
    previewsRef.current.forEach((preview) => URL.revokeObjectURL(preview));
  }, []);

  const setCandidateFile = (index: number, file: File | null) => {
    setCandidates((current) => current.map((candidate, candidateIndex) => {
      if (candidateIndex !== index) return candidate;
      if (candidate.preview) URL.revokeObjectURL(candidate.preview);
      return { file, preview: file ? URL.createObjectURL(file) : null };
    }));
  };

  const ready =
    Boolean(channel.trim() && title.trim()) && candidates.every((candidate) => candidate.file);

  const addCandidate = () => {
    if (candidates.length < 3) setCandidates((current) => [...current, emptyDraft()]);
  };

  const removeThird = () => {
    setCandidates((current) => {
      const removed = current[2];
      if (removed?.preview) URL.revokeObjectURL(removed.preview);
      return current.slice(0, 2);
    });
  };

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    const images = candidates.map((candidate) => candidate.file).filter((file): file is File => Boolean(file));
    if (!ready || images.length !== candidates.length) return;
    setState('loading');
    setError('');
    try {
      const ranking = await rankThumbnailsV2({
        images,
        title: title.trim(),
        channel: channel.trim(),
        niche: niche.trim() || undefined,
      });
      setResult(ranking);
      setState('result');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The comparison could not be completed.');
      setState('error');
    }
  };

  const reset = () => {
    setResult(null);
    setState('form');
    setError('');
  };

  return (
    <div className="analysis-page analysis-page-wide">
      <header className="page-header">
        <span className="eyebrow">Candidate ranker</span>
        <h1>Compare images under one shared publishing context</h1>
        <p className="lede">
          Two or three thumbnails, one title, one channel. This removes context drift and makes
          every visible difference an image-level difference.
        </p>
      </header>

      {(state === 'form' || state === 'error') && (
        <form className="analysis-form" onSubmit={handleSubmit}>
          <div className="form-context-grid form-context-grid-three">
            <div className="field">
              <label htmlFor="rank-channel">Channel handle or ID</label>
              <input
                id="rank-channel"
                value={channel}
                onChange={(event) => setChannel(event.target.value)}
                placeholder="@channel or UC…"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="rank-title">Shared video title</label>
              <input
                id="rank-title"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                maxLength={100}
                placeholder="Applied to every candidate"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="rank-niche">Niche override <span className="optional">optional</span></label>
              <input
                id="rank-niche"
                value={niche}
                onChange={(event) => setNiche(event.target.value)}
                placeholder="Infer from channel"
              />
            </div>
          </div>

          <div className={`candidate-input-grid candidate-count-${candidates.length}`}>
            {candidates.map((candidate, index) => (
              <fieldset className="candidate-input" key={index}>
                <legend>Candidate {index + 1}</legend>
                <ImageInput
                  label={`Thumbnail ${index + 1}`}
                  onImageChange={(file) => setCandidateFile(index, file)}
                />
              </fieldset>
            ))}
          </div>

          <div className="candidate-actions">
            {candidates.length === 2 ? (
              <button className="btn btn-secondary" type="button" onClick={addCandidate}>
                <Plus aria-hidden="true" size={16} />
                Add third candidate
              </button>
            ) : (
              <button className="btn btn-secondary" type="button" onClick={removeThird}>
                <Trash2 aria-hidden="true" size={16} />
                Remove third candidate
              </button>
            )}
          </div>

          {state === 'error' && (
            <div className="error-panel" role="alert">
              <AlertCircle aria-hidden="true" size={18} />
              <span>{error}</span>
            </div>
          )}

          <button className="btn btn-primary btn-wide" type="submit" disabled={!ready}>
            <Layers3 aria-hidden="true" size={18} />
            Compare {candidates.length} candidates
          </button>
          <p className="form-footnote">
            A rubric ordering is shown only when every candidate meets the same coverage contract.
          </p>
        </form>
      )}

      {state === 'loading' && (
        <div className="loading-panel" role="status" aria-live="polite">
          <LoaderCircle className="spin" aria-hidden="true" size={26} />
          <div>
            <strong>Measuring candidates on identical inputs</strong>
            <p>The shared title, channel, and niche stay fixed for every image.</p>
          </div>
        </div>
      )}

      {state === 'result' && result && (
        <div className="analysis-results">
          <div className="result-toolbar">
            <button className="btn btn-secondary" type="button" onClick={reset}>
              <ArrowLeft aria-hidden="true" size={16} />
              Change candidates
            </button>
            <span className="data-note">
              {result.candidates.length} candidates measured together
            </span>
          </div>

          <EvidenceLayer
            tone="rubric"
            label="Research-informed rubric"
            title="Design ordering and criterion differences"
            description="Every candidate was measured under the same title and channel. This ordering describes the provisional design rubric only."
            available={result.rubric_ranking.available}
            source={`Shared title: ${result.shared_context.title}`}
          >
            {result.rubric_ranking.available ? (
              <ol className="ranking-order">
                {result.rubric_ranking.ordering.map((row) => (
                  <li key={row.candidate}>
                    <span>#{row.rank}</span>
                    <strong>Candidate {row.candidate}</strong>
                    <span className="text-data">{row.score.toFixed(1)} / 100</span>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="inline-notice">{result.rubric_ranking.reason}</p>
            )}

            <div className={`candidate-result-grid candidate-count-${result.candidates.length}`}>
              {result.candidates.map((candidate, index) => (
                <article className="candidate-result" key={candidate.candidate}>
                  <header>
                    <span className="candidate-label">Candidate {candidate.candidate}</span>
                    <strong className="text-data">
                      {candidate.rubric.score === null
                        ? `${Math.round(candidate.rubric.score_coverage * 100)}% covered`
                        : `${candidate.rubric.score.toFixed(0)} / 100`}
                    </strong>
                  </header>
                  {candidates[index]?.preview && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={candidates[index].preview ?? ''}
                      alt={`Candidate ${candidate.candidate}`}
                    />
                  )}
                  {candidate.observations.length > 0 && (
                    <ul className="candidate-observations">
                      {candidate.observations.slice(0, 2).map((observation) => (
                        <li key={observation}>{observation}</li>
                      ))}
                    </ul>
                  )}
                  <RubricBars rubric={candidate.rubric} />
                </article>
              ))}
            </div>

            <div className="heatmap-section">
              <h3>Criterion-difference heatmap</h3>
              <p>Color shows relative position within this candidate set, not expected performance.</p>
              <CandidateHeatmap
                rows={result.criterion_difference_heatmap}
                count={result.candidates.length}
              />
            </div>
          </EvidenceLayer>

          <EvidenceLayer
            tone="context"
            label="Channel context"
            title="Shared reference context"
            description="All candidates use the same recent-upload reference. Feature percentiles describe similarity and difference only."
            available={result.candidates.every((candidate) => candidate.channel_context.available)}
            source={`${result.shared_context.channel} · niche: ${result.shared_context.niche}`}
          >
            <div className="context-summary-grid">
              {result.candidates.map((candidate) => (
                <div key={candidate.candidate}>
                  <strong>Candidate {candidate.candidate}</strong>
                  <span>{candidate.channel_context.reference_uploads} reference uploads</span>
                  <span>{Object.keys(candidate.channel_context.percentiles).length} feature percentiles</span>
                </div>
              ))}
            </div>
          </EvidenceLayer>

          <EvidenceLayer
            tone="prediction"
            label="Empirical prediction"
            title="Performance ordering"
            description="Performance ranking is independently gated. A descriptive rubric order cannot populate this field."
            available={result.performance_prediction.available}
          >
            <PredictionState prediction={result.performance_prediction} />
          </EvidenceLayer>
        </div>
      )}
    </div>
  );
}
