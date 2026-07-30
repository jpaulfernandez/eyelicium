import { V5_CATEGORIES } from './v5';

const STUDY_THUMBNAILS: Record<string, string[]> = {
  news_politics: ['0001', '0219', '0314', '0425'],
  education: ['0002', '0186', '0298', '0428'],
  finance_business: ['0003', '0126', '0224', '0410'],
  food_cooking: ['0005', '0134', '0201', '0359'],
  lifestyle: ['0008', '0095', '0275', '0377'],
  gaming: ['0009', '0120', '0303', '0442'],
  fitness_health: ['0010', '0133', '0304', '0395'],
  technology: ['0011', '0111', '0269', '0412'],
  music_podcasts: ['0022', '0118', '0258', '0433'],
  entertainment: ['0033', '0171', '0288', '0405'],
};

const CATEGORY_ALIASES: Record<string, keyof typeof STUDY_THUMBNAILS> = {
  tech: 'technology',
  vlog: 'lifestyle',
  beauty_fashion: 'lifestyle',
  travel_lifestyle: 'lifestyle',
  general: 'entertainment',
};

function stableOffset(value: string, length: number) {
  const total = Array.from(value).reduce(
    (sum, character) => sum + (character.codePointAt(0) ?? 0),
    0,
  );
  return total % length;
}

export function categoryLabel(category: string) {
  return (
    V5_CATEGORIES.find((option) => option.value === category)?.label ??
    'YouTube'
  );
}

export function studyThumbnailsFor(category: string, seed: string, count = 3) {
  const sourceKey = CATEGORY_ALIASES[category] ?? category;
  const source =
    STUDY_THUMBNAILS[sourceKey] ?? STUDY_THUMBNAILS.entertainment;
  const offset = stableOffset(`${category}:${seed}`, source.length);

  return Array.from({ length: Math.min(count, source.length) }, (_, index) => {
    const id = source[(offset + index) % source.length];
    return `/study-thumbnails/stimulus-${id}.webp`;
  });
}
