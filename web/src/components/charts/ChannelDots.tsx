import React from 'react';
import { Figure } from './Figure';

/**
 * One dot per held-out channel, filled when the model beat chance on it.
 *
 * A count, not a ranking: we publish how many channels cleared 50%, so the dots
 * are deliberately unordered and unlabelled. Reading a magnitude into any single
 * dot would be reading something we did not measure.
 */
export function ChannelDots({ above, total }: { above: number; total: number }) {
  const dots = Array.from({ length: total }, (_, i) => i < above);
  const share = ((above / total) * 100).toFixed(0);

  return (
    <Figure
      title="How many channels the model actually helped on"
      note={
        <>
          {above} of {total} held-out channels scored better than a coin flip. A useful model
          would fill nearly this whole grid — {share}% is the honest picture of a signal that
          exists but is thin, and on the other {total - above} it was no better than guessing.
        </>
      }
      tableLabel="View these counts as a table"
      table={
        <table className="data-table">
          <thead>
            <tr>
              <th scope="col">Outcome on a held-out channel</th>
              <th scope="col">Channels</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Better than chance</td>
              <td className="text-data">{above}</td>
            </tr>
            <tr>
              <td>At or below chance</td>
              <td className="text-data">{total - above}</td>
            </tr>
            <tr>
              <td>Total evaluated</td>
              <td className="text-data">{total}</td>
            </tr>
          </tbody>
        </table>
      }
    >
      <div
        className="dotgrid"
        role="img"
        aria-label={`${above} of ${total} channels scored better than chance`}
      >
        {dots.map((filled, i) => (
          <span key={i} className={`dotgrid-dot${filled ? ' dotgrid-dot-on' : ''}`} />
        ))}
      </div>
      <div className="scale-legend" aria-hidden="true">
        <span className="legend-item">
          <span className="legend-swatch legend-swatch-point" />
          Better than chance ({above})
        </span>
        <span className="legend-item">
          <span className="legend-swatch legend-swatch-off" />
          At or below chance ({total - above})
        </span>
      </div>
    </Figure>
  );
}
