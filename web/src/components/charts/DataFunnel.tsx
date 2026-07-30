import React from 'react';
import { Figure } from './Figure';
import type { FunnelStage } from '../../lib/datasetShape';

/**
 * How 9,846 collected videos became the set the model was fitted on.
 *
 * Each stage is one eligibility rule, applied in the order the training code
 * applies it, so the drops are attributable rather than a single "we cleaned
 * the data" hand-wave.
 */
export function DataFunnel({ stages }: { stages: FunnelStage[] }) {
  const first = stages[0];

  return (
    <Figure
      title="From collected videos to training rows"
      note={
        <>
          Every filter here was fixed before the data was collected, and each one exists because
          the label would be meaningless without it. Two stages drop nothing, which is the point:
          no video was lost to a missing view count, and none reached the model without a
          thumbnail we could actually read.
        </>
      }
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Stage</th>
              <th scope="col">Videos</th>
              <th scope="col">Channels</th>
              <th scope="col">Dropped</th>
            </tr>
          </thead>
          <tbody>
            {stages.map((stage, i) => {
              const dropped = i === 0 ? 0 : stages[i - 1].videos - stage.videos;
              return (
                <tr key={stage.id}>
                  <td>{stage.description}</td>
                  <td className="text-data">{stage.videos.toLocaleString()}</td>
                  <td className="text-data">{stage.channels}</td>
                  <td className="text-data">{dropped > 0 ? `−${dropped.toLocaleString()}` : '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      }
    >
      <ol className="funnel">
        {stages.map((stage, i) => {
          const dropped = i === 0 ? 0 : stages[i - 1].videos - stage.videos;
          const width = (stage.videos / first.videos) * 100;
          const isLast = i === stages.length - 1;
          return (
            <li className="funnel-step" key={stage.id}>
              <div className="funnel-head">
                <span className="funnel-desc">{stage.description}</span>
                {dropped > 0 && <span className="funnel-drop">−{dropped.toLocaleString()}</span>}
              </div>
              <div className="funnel-track">
                <span
                  className={`funnel-fill${isLast ? ' funnel-fill-final' : ''}`}
                  style={{ width: `${width}%` }}
                />
              </div>
              <p className="funnel-meta text-data">
                {stage.videos.toLocaleString()} videos
                <span className="text-mute"> · {stage.channels} channels</span>
              </p>
            </li>
          );
        })}
      </ol>
    </Figure>
  );
}
