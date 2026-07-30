'use client';

import React, { CSSProperties, useEffect, useMemo, useState } from 'react';
import { BookOpen, Eye, ScanLine } from 'lucide-react';
import { NormalizedBox, OverlayGeometry } from '../lib/api';

type OverlayKey = 'safe' | 'badge' | 'focal' | 'saliency' | 'text' | 'faces';

const OVERLAY_LABELS: Array<{ key: OverlayKey; label: string }> = [
  // Plain language: the measurement names live behind the measurements toggle.
  { key: 'safe', label: 'Safe area' },
  { key: 'badge', label: 'Where the timestamp sits' },
  { key: 'focal', label: 'Focal region' },
  { key: 'saliency', label: 'Saliency field' },
  { key: 'text', label: 'Text' },
  { key: 'faces', label: 'Faces' },
];

const OVERLAY_DICTIONARY: Array<{
  key: OverlayKey;
  term: string;
  definition: string;
}> = [
  {
    key: 'saliency',
    term: 'Saliency',
    definition:
      'An image-based estimate of where contrast may pull the eye first. It is not eye tracking.',
  },
  {
    key: 'focal',
    term: 'Focal region',
    definition:
      'The strongest connected region in the saliency map. It may overlap the subject, but it is not object recognition.',
  },
  {
    key: 'text',
    term: 'Text box',
    definition:
      'A region the detector reads as visible words or letter-like shapes.',
  },
  {
    key: 'faces',
    term: 'Face box',
    definition:
      'A likely human face detected in the frame. A box does not measure emotion.',
  },
  {
    key: 'safe',
    term: 'Safe area',
    definition:
      'The central region least likely to be clipped or covered in common feed layouts.',
  },
  {
    key: 'badge',
    term: 'Timestamp',
    definition:
      'The lower-right area YouTube usually covers with the video duration.',
  },
];

const CRITERION_OVERLAYS: Record<string, OverlayKey[]> = {
  small_screen_readability: ['safe', 'badge', 'text'],
  visual_hierarchy: ['focal', 'saliency'],
  subject_separation: ['focal'],
  controlled_clutter: ['saliency'],
  title_thumbnail_complementarity: ['text'],
  emotional_visual_hook: [],
  channel_niche_fit: [],
};

function boxStyle(box: NormalizedBox): CSSProperties {
  return {
    left: `${box.x * 100}%`,
    top: `${box.y * 100}%`,
    width: `${box.width * 100}%`,
    height: `${box.height * 100}%`,
  };
}

export function AnnotatedThumbnail({
  src,
  alt,
  overlays,
  activeCriterion,
  insights = [],
}: {
  src: string;
  alt: string;
  overlays: OverlayGeometry;
  activeCriterion?: string;
  insights?: Array<{ label: string; text: string }>;
}) {
  const [enabled, setEnabled] = useState<Record<OverlayKey, boolean>>({
    safe: false,
    badge: true,
    focal: true,
    saliency: true,
    text: true,
    faces: true,
  });

  useEffect(() => {
    if (!activeCriterion || !(activeCriterion in CRITERION_OVERLAYS)) return;
    const selected = new Set(CRITERION_OVERLAYS[activeCriterion]);
    setEnabled({
      safe: selected.has('safe'),
      badge: selected.has('badge'),
      focal: selected.has('focal'),
      saliency: selected.has('saliency'),
      text: selected.has('text'),
      faces: selected.has('faces'),
    });
  }, [activeCriterion]);

  const saliencyCells = useMemo(() => {
    const flat = overlays.saliency_grid.values.flat();
    const max = Math.max(...flat, 0.001);
    return flat.map((value) => value / max);
  }, [overlays.saliency_grid.values]);

  return (
    <div className="annotation-workbench">
      <div>
        <div className="annotated-frame">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={src} alt={alt} />
          {enabled.saliency && (
            <>
              <div
                className="saliency-grid"
                style={{
                  gridTemplateColumns: `repeat(${overlays.saliency_grid.columns}, 1fr)`,
                  gridTemplateRows: `repeat(${overlays.saliency_grid.rows}, 1fr)`,
                }}
                aria-hidden="true"
              >
                {saliencyCells.map((opacity, index) => (
                  <span key={index} style={{ opacity: Math.max(0.04, opacity * 0.58) }} />
                ))}
              </div>
              <span className="overlay-inline-label overlay-inline-saliency">
                saliency field
              </span>
            </>
          )}
          {enabled.safe && (
            <span className="overlay-box overlay-safe" style={boxStyle(overlays.safe_zone)}>
              <i>safe area</i>
            </span>
          )}
          {enabled.badge && (
            <span className="overlay-box overlay-badge" style={boxStyle(overlays.duration_badge)}>
              timestamp
            </span>
          )}
          {enabled.focal && overlays.focal_region && (
            <span className="overlay-box overlay-focal" style={boxStyle(overlays.focal_region)}>
              <i>focal region</i>
            </span>
          )}
          {enabled.text && overlays.text_boxes.map((box, index) => (
            <span className="overlay-box overlay-text" style={boxStyle(box)} key={`text-${index}`}>
              <i>text</i>
            </span>
          ))}
          {enabled.faces && overlays.face_boxes.map((box, index) => (
            <span className="overlay-box overlay-face" style={boxStyle(box)} key={`face-${index}`}>
              <i>face</i>
            </span>
          ))}
        </div>
        <div className="overlay-controls" aria-label="Thumbnail overlays">
          {OVERLAY_LABELS.map(({ key, label }) => {
            const unavailable =
              (key === 'text' && !overlays.availability.text_boxes.available) ||
              (key === 'faces' && !overlays.availability.face_boxes.available);
            return (
              <button
                className="overlay-toggle"
                key={key}
                type="button"
                aria-pressed={enabled[key]}
                disabled={unavailable}
                onClick={() =>
                  setEnabled((current) => ({ ...current, [key]: !current[key] }))
                }
              >
                {label}
              </button>
            );
          })}
        </div>
        {activeCriterion && CRITERION_OVERLAYS[activeCriterion]?.length === 0 && (
          <p className="annotation-context">
            This check uses semantic comparison, so no spatial box is drawn on the image.
          </p>
        )}
      </div>
      <aside className="annotation-dictionary">
        <div className="annotation-dictionary-heading">
          <BookOpen aria-hidden="true" size={17} />
          <div>
            <strong>Visual dictionary</strong>
            <span>What each mark means</span>
          </div>
        </div>
        <dl>
          {OVERLAY_DICTIONARY.map((item) => {
            const unavailable =
              (item.key === 'text' && !overlays.availability.text_boxes.available) ||
              (item.key === 'faces' && !overlays.availability.face_boxes.available) ||
              (item.key === 'focal' && !overlays.focal_region);
            if (unavailable) return null;
            return (
              <div key={item.key}>
                <dt>
                  <span className={`dictionary-key is-${item.key}`} aria-hidden="true" />
                  {item.term}
                </dt>
                <dd>{item.definition}</dd>
              </div>
            );
          })}
        </dl>
        {insights.length > 0 && (
          <div className="annotation-insights">
            <strong>
              <Eye aria-hidden="true" size={15} />
              What we see
            </strong>
            <ul>
              {insights.map((insight) => (
                <li key={insight.label}>
                  <b>{insight.label}</b>
                  <span>{insight.text}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
        <span className="annotation-key">
          <ScanLine aria-hidden="true" size={14} />
          Geometry is estimated from this image and is not retained.
        </span>
      </aside>
    </div>
  );
}
