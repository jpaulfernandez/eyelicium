import React from 'react';
import { V2ProfileUpload } from '../lib/api';

export function RubricPerformanceScatter({ uploads }: { uploads: V2ProfileUpload[] }) {
  const points = uploads.flatMap((upload) => {
    const score = upload.rubric?.score;
    const ratio = upload.observed_relative_performance?.ratio;
    if (score === null || score === undefined || ratio === null || ratio === undefined) return [];
    return [{ upload, score, ratio }];
  });
  const maxRatio = Math.max(2, ...points.map((point) => point.ratio));

  if (points.length < 2) {
    return (
      <p className="empty-state">
        The scatterplot needs at least two uploads with both a covered rubric score and an
        observed causal-history baseline.
      </p>
    );
  }

  return (
    <figure className="scatter-figure">
      <div className="scatter-y-label">Observed performance ratio</div>
      {/* role="group", not role="img": each point is a focusable link, and an
          img-role container must not hold focusable content (WCAG 4.1.2). */}
      <div
        className="scatter-plot"
        role="group"
        aria-label={`Scatterplot with ${points.length} uploads`}
      >
        <span className="scatter-reference" style={{ bottom: `${(1 / maxRatio) * 100}%` }} />
        {points.map(({ upload, score, ratio }) => (
          <a
            href={upload.youtube_url}
            target="_blank"
            rel="noreferrer"
            className={`scatter-point scatter-${upload.observed_relative_performance?.class ?? 'neutral'}`}
            style={{ left: `${score}%`, bottom: `${Math.min(1, ratio / maxRatio) * 100}%` }}
            aria-label={`${upload.title}: rubric ${score.toFixed(0)}, observed ${ratio.toFixed(2)} times baseline`}
            title={`${upload.title}\nRubric ${score.toFixed(0)} · Observed ${ratio.toFixed(2)}× baseline`}
            key={upload.video_id}
          />
        ))}
      </div>
      <figcaption>
        <span>0</span>
        <span>Provisional design rubric</span>
        <span>100</span>
      </figcaption>
    </figure>
  );
}
