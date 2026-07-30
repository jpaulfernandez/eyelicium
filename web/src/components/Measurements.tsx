/**
 * Renders the measurements the backend took from a submitted thumbnail.
 *
 * These are direct readings of the image, not model output, so they stay
 * meaningful while the predictive branch is disabled — they are the substance
 * of the diagnostic product.
 */

const LABELS: Record<string, { label: string; unit: string; hint: string }> = {
  text_coverage_pct: {
    label: 'On-image text',
    unit: '%',
    hint: 'Share of the frame covered by text-like shapes.',
  },
  largest_face_like_region_pct: {
    label: 'Largest face-like area',
    unit: '%',
    hint: 'Biggest connected skin-tone region. A proxy for a face, not a face detector.',
  },
  skin_area_pct: {
    label: 'Total skin-tone area',
    unit: '%',
    hint: 'All skin-tone pixels. Also responds to wood and sand tones.',
  },
  brightness_pct: {
    label: 'Brightness',
    unit: '%',
    hint: 'Mean pixel brightness across the frame.',
  },
  contrast: {
    label: 'Contrast',
    unit: '',
    hint: 'Spread of light to dark. Higher reads as punchier.',
  },
  colorfulness: {
    label: 'Colourfulness',
    unit: '',
    hint: 'How varied and saturated the palette is.',
  },
  edge_density_pct: {
    label: 'Visual detail',
    unit: '%',
    hint: 'Share of the frame made of edges. High means busy.',
  },
  dominant_color_share_pct: {
    label: 'Dominant colour share',
    unit: '%',
    hint: 'How much one hue family owns the frame.',
  },
  title_characters: {
    label: 'Title length',
    unit: ' chars',
    hint: 'Characters in the submitted title.',
  },
  title_caps_pct: {
    label: 'Title capitals',
    unit: '%',
    hint: 'Share of letters in the title that are uppercase.',
  },
};

export function Measurements({
  detected,
  heading = 'What we measured',
  /** Drop the card wrapper when this is already nested inside one (e.g. a tab). */
  bare = false,
}: {
  detected: Record<string, number>;
  heading?: string;
  bare?: boolean;
}) {
  const rows = Object.entries(LABELS).filter(([key]) => detected[key] !== undefined);
  if (rows.length === 0) return null;

  const Wrapper = bare ? 'div' : 'section';

  return (
    <Wrapper className={bare ? undefined : 'card'}>
      {!bare && <h3 className="text-28" style={{ marginBottom: '4px' }}>{heading}</h3>}
      <p className="text-14 text-mute" style={{ marginBottom: '16px' }}>
        Read directly off the image and title you submitted. No prediction involved.
      </p>
      <dl
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
          gap: '16px',
          margin: 0,
        }}
      >
        {rows.map(([key, meta]) => (
          <div key={key}>
            <dt className="text-14 text-mute" style={{ marginBottom: '2px' }}>{meta.label}</dt>
            <dd className="text-data" style={{ fontSize: '24px', margin: '0 0 2px' }}>
              {detected[key]}
              {meta.unit}
            </dd>
            <p className="text-14 text-mute" style={{ margin: 0, lineHeight: 1.5 }}>{meta.hint}</p>
          </div>
        ))}
      </dl>
    </Wrapper>
  );
}
