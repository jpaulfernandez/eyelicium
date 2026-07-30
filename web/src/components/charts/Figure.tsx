import React from 'react';

/**
 * Wrapper shared by every chart on the methodology page.
 *
 * Two rules it enforces for free: a chart always carries the sentence that says
 * what it is, and a chart always has a table twin, so nothing on this page is
 * readable only by eye.
 */
export function Figure({
  title,
  note,
  children,
  table,
  tableLabel = 'View this chart as a table',
}: {
  title: string;
  note?: React.ReactNode;
  children: React.ReactNode;
  table: React.ReactNode;
  tableLabel?: string;
}) {
  return (
    <figure className="figure">
      <figcaption className="figure-head">
        <h3 className="figure-title">{title}</h3>
        {note && <p className="figure-note">{note}</p>}
      </figcaption>
      <div className="figure-plot">{children}</div>
      <details className="figure-table">
        <summary className="text-14 text-mute">{tableLabel}</summary>
        <div
          className="figure-table-scroll"
          role="region"
          aria-label={`${title} data table`}
          tabIndex={0}
        >
          {table}
        </div>
      </details>
    </figure>
  );
}
