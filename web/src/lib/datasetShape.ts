import fs from 'fs';
import path from 'path';

/**
 * The shape of the data the model was fitted on.
 *
 * Written by scripts/write_dataset_shape.py, which counts the same files the
 * training run read and refuses to emit anything if those files have drifted
 * from the sealed run. As with release metrics there are no fallback constants:
 * a missing artifact hides the charts rather than inventing them.
 */
export interface DatasetShape {
  anchoredToTrainedAt: string;
  thresholds: {
    minAgeDays: number;
    minDurationSeconds: number;
    minVideosPerChannel: number;
  };
  funnel: FunnelStage[];
  totals: { videos: number; channels: number; features: number; folds: number };
  labelBalance: { outperformed: number; underperformed: number };
  videosPerChannel: Distribution;
  ageDays: Distribution;
  viewCount: { min: number; median: number; max: number };
  categories: CategoryCount[];
}

export interface FunnelStage {
  id: string;
  description: string;
  videos: number;
  channels: number;
}

export interface Bucket {
  label: string;
  count: number;
}

export interface Distribution {
  min: number;
  median: number;
  max: number;
  p25?: number;
  p75?: number;
  histogram: Bucket[];
}

export interface CategoryCount {
  key: string;
  label: string;
  videos: number;
}

export function loadDatasetShape(): DatasetShape | null {
  const shapePath = path.resolve(
    process.cwd(),
    '..',
    'artifacts',
    'reports',
    'dataset-shape.json',
  );

  let raw: Record<string, any>;
  try {
    raw = JSON.parse(fs.readFileSync(shapePath, 'utf-8'));
  } catch {
    return null;
  }

  if (!Array.isArray(raw.funnel) || !raw.totals) return null;

  return {
    anchoredToTrainedAt: raw.anchored_to_trained_at,
    thresholds: {
      minAgeDays: raw.thresholds.min_age_days,
      minDurationSeconds: raw.thresholds.min_duration_seconds,
      minVideosPerChannel: raw.thresholds.min_videos_per_channel,
    },
    funnel: raw.funnel,
    totals: raw.totals,
    labelBalance: {
      outperformed: raw.label_balance.outperformed,
      underperformed: raw.label_balance.underperformed,
    },
    videosPerChannel: raw.videos_per_channel,
    ageDays: raw.age_days,
    viewCount: raw.view_count,
    categories: raw.categories,
  };
}

/** Machine feature names are for the training code; these are for readers. */
export const FEATURE_LABELS: Record<string, string> = {
  brightness_mean: 'Brightness',
  brightness_std: 'Brightness variation',
  dark_pixel_frac: 'Share of dark pixels',
  bright_pixel_frac: 'Share of blown-out pixels',
  contrast_rms: 'Contrast',
  saturation_mean: 'Saturation',
  saturation_std: 'Saturation variation',
  vivid_pixel_frac: 'Share of vivid pixels',
  colorfulness: 'Colourfulness',
  warm_hue_frac: 'Share of warm hues',
  red_frac: 'Share of red',
  hue_entropy: 'Hue spread',
  dominant_color_frac: 'Dominant colour share',
  edge_density: 'Edge density',
  detail_energy: 'Detail energy',
  center_border_contrast: 'Centre vs border contrast',
  luma_third_spread: 'Light spread across thirds',
  text_area_frac: 'On-image text coverage',
  text_region_count: 'Number of text regions',
  text_band_concentration: 'How tightly text bands',
  skin_area_frac: 'Skin-tone area',
  largest_skin_blob_frac: 'Largest skin-tone region',
  skin_blob_count: 'Number of skin-tone regions',
  title_length: 'Title length',
  title_word_count: 'Title word count',
  title_caps_ratio: 'Title capitals',
  title_allcaps_words: 'ALL-CAPS words in title',
  title_avg_word_length: 'Average word length',
  title_digit_count: 'Digits in title',
  title_has_question: 'Title asks a question',
  title_has_exclamation: 'Title has an exclamation mark',
  title_has_bracket: 'Title has brackets',
  title_symbol_frac: 'Symbols in title',
  title_emoji_count: 'Emoji in title',
};

export function featureLabel(name: string): string {
  return FEATURE_LABELS[name] ?? name.replace(/_/g, ' ');
}
