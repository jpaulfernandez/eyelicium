import crypto from 'crypto';
import fs from 'fs';
import path from 'path';

export interface CategoryRange {
  key: string;
  label: string;
  rows: number;
  channels: number;
  q1: number;
  median: number;
  q3: number;
}

export interface V5PublicEvidence {
  thumbnailCount: number | null;
  referenceChannels: number | null;
  categoryCount: number | null;
  categoryRanges: CategoryRange[];
}

function rootPath(...parts: string[]): string {
  return path.resolve(process.cwd(), '..', ...parts);
}

function readJson(filePath: string): Record<string, any> | null {
  try {
    const payload = JSON.parse(fs.readFileSync(filePath, 'utf-8'));
    return payload && typeof payload === 'object' && !Array.isArray(payload)
      ? payload
      : null;
  } catch {
    return null;
  }
}

function sha256(filePath: string): string | null {
  try {
    return crypto.createHash('sha256').update(fs.readFileSync(filePath)).digest('hex');
  } catch {
    return null;
  }
}

function verifiedCategoryArtifact(): Record<string, any> | null {
  const artifactPath = rootPath('artifacts', 'v5', 'category-reference.json');
  const artifact = readJson(artifactPath);
  if (
    !artifact ||
    artifact.schema_version !== 'thumbnail-signal-v5-category-reference-v1' ||
    typeof artifact.framework_config_sha256 !== 'string'
  ) {
    return null;
  }
  if (
    sha256(rootPath('config', 'v5', 'framework.yaml')) !==
    artifact.framework_config_sha256
  ) {
    return null;
  }
  for (const unknownSource of Object.values(artifact.sources ?? {})) {
    const source = unknownSource as Record<string, unknown>;
    if (
      !source ||
      typeof source !== 'object' ||
      typeof source.path !== 'string' ||
      typeof source.sha256 !== 'string' ||
      sha256(rootPath(...source.path.split('/'))) !== source.sha256
    ) {
      return null;
    }
  }
  return artifact;
}

export function loadV5PublicEvidence(): V5PublicEvidence {
  const categoryArtifact = verifiedCategoryArtifact();
  const categories =
    categoryArtifact?.categories && typeof categoryArtifact.categories === 'object'
      ? categoryArtifact.categories
      : null;

  const rangeKeys = ['gaming', 'finance_business'] as const;
  const categoryRanges = categories
    ? rangeKeys.flatMap((key) => {
        const row = categories[key];
        const overall = row?.quantiles?.overall;
        if (
          !row ||
          !overall ||
          ![row.rows, row.channels, overall.q1, overall.median, overall.q3].every(
            (value) => typeof value === 'number',
          )
        ) {
          return [];
        }
        return [
          {
            key,
            label: row.label,
            rows: row.rows,
            channels: row.channels,
            q1: overall.q1,
            median: overall.median,
            q3: overall.q3,
          },
        ];
      })
    : [];

  return {
    thumbnailCount:
      typeof categoryArtifact?.thumbnail_count === 'number'
        ? categoryArtifact.thumbnail_count
        : null,
    referenceChannels:
      typeof categories?.general?.channels === 'number'
        ? categories.general.channels
        : null,
    categoryCount: categories ? Object.keys(categories).length : null,
    categoryRanges,
  };
}
