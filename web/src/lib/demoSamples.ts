export interface DemoThumbnail {
  id: string;
  label: string;
  title: string;
  category: string;
  src: string;
}

export const SINGLE_DEMO_SAMPLES: DemoThumbnail[] = [
  {
    id: 'education',
    label: 'Education',
    title: 'Has this universe existed before?',
    category: 'education',
    src: '/study-thumbnails/stimulus-0002.webp',
  },
  {
    id: 'technology',
    label: 'Technology',
    title: 'Samsung Galaxy A75 Pro: what changed?',
    category: 'tech',
    src: '/study-thumbnails/stimulus-0011.webp',
  },
  {
    id: 'food',
    label: 'Food and cooking',
    title: 'The carrot cake that took years to perfect',
    category: 'food_cooking',
    src: '/study-thumbnails/stimulus-0005.webp',
  },
];

export const PAIR_DEMO_SAMPLE = {
  id: 'technology-pair',
  label: 'Technology sample pair',
  title: 'The technology worth watching this year',
  category: 'tech',
  a: '/study-thumbnails/stimulus-0011.webp',
  b: '/study-thumbnails/stimulus-0412.webp',
} as const;

export async function demoImageFile(src: string, name: string): Promise<File> {
  const response = await fetch(src, { cache: 'force-cache' });
  if (!response.ok) {
    throw new Error('That sample image could not be loaded. Please try another.');
  }
  const blob = await response.blob();
  return new File([blob], `${name}.webp`, {
    type: blob.type || 'image/webp',
  });
}
