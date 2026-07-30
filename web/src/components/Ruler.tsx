import React from 'react';
import { percentileSentence, positionSentence } from '../lib/copy';

export interface RulerThumbnail {
  id: string;
  url: string;
  score: number;
  title?: string;
  youtubeUrl?: string;
  isCandidate?: boolean;
}

interface RulerProps {
  /** Thumbnails to display; sorted weakest → strongest by score. */
  thumbnails: RulerThumbnail[];
  /** Position info — omit when just showing a channel lineup with no candidate. */
  belowCount?: number;
  totalCount?: number;
  percentileInterval?: [number, number];
}

export function Ruler({ thumbnails, belowCount, totalCount, percentileInterval }: RulerProps) {
  const sorted = [...thumbnails].sort((a, b) => a.score - b.score);
  const hasCandidate = sorted.some((t) => t.isCandidate);

  return (
    <div style={{ margin: '8px 0' }}>
      {belowCount !== undefined && totalCount !== undefined && (
        <p className="text-16" style={{ marginBottom: '4px' }}>
          {positionSentence(belowCount, totalCount)}
        </p>
      )}
      {percentileInterval && (
        <p className="text-14 text-mute">{percentileSentence(percentileInterval)}</p>
      )}

      <div
        className="ruler-scroll"
        tabIndex={0}
        role="list"
        aria-label={
          hasCandidate
            ? 'Channel lineup with your thumbnail placed in it, ordered from weaker to stronger. Scrollable.'
            : 'Channel lineup ordered from weaker to stronger performance signal. Scrollable.'
        }
      >
        {sorted.map((thumb) => {
          const content = (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={thumb.url} alt="" loading="lazy" width={160} height={90} />
          );
          const itemClass = `ruler-item${thumb.isCandidate ? ' ruler-item-candidate' : ''}`;
          const accessibleName = thumb.isCandidate
            ? `Your thumbnail: ${thumb.title ?? 'candidate'}`
            : thumb.title ?? 'Channel thumbnail';

          return (
            <div key={thumb.id} role="listitem" style={{ position: 'relative', flexShrink: 0 }}>
              {thumb.isCandidate && (
                <span className="chip chip-bolt" style={{ position: 'absolute', top: '-14px', left: '8px', zIndex: 1 }}>
                  Yours
                </span>
              )}
              {thumb.youtubeUrl ? (
                <a
                  href={thumb.youtubeUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className={itemClass}
                  aria-label={`${accessibleName} — opens on YouTube`}
                >
                  {content}
                </a>
              ) : (
                <span className={itemClass} aria-label={accessibleName}>
                  {content}
                </span>
              )}
            </div>
          );
        })}
      </div>

      <div className="ruler-axis" aria-hidden="true">
        <span>← Weaker signal</span>
        <span>Stronger signal →</span>
      </div>

      {/* Data available as a table for screen readers and non-visual access (spec 19.7) */}
      <details style={{ marginTop: '12px' }}>
        <summary className="text-14 text-mute" style={{ cursor: 'pointer' }}>
          View this lineup as a table
        </summary>
        <table className="data-table" style={{ marginTop: '8px' }}>
          <thead>
            <tr>
              <th scope="col">Rank (weak → strong)</th>
              <th scope="col">Video</th>
              <th scope="col">Who</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((thumb, i) => (
              <tr key={thumb.id}>
                <td className="text-data">{i + 1}</td>
                <td>
                  {thumb.youtubeUrl ? (
                    <a href={thumb.youtubeUrl} target="_blank" rel="noopener noreferrer">
                      {thumb.title ?? 'Untitled'}
                    </a>
                  ) : (
                    thumb.title ?? 'Untitled'
                  )}
                </td>
                <td>{thumb.isCandidate ? 'Your candidate' : 'Channel upload'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  );
}
