export const V5_CATEGORIES = [
  { value: 'tech', label: 'Technology' },
  { value: 'gaming', label: 'Gaming' },
  { value: 'education', label: 'Education' },
  { value: 'vlog', label: 'Vlog' },
  { value: 'entertainment', label: 'Entertainment' },
  { value: 'news_politics', label: 'News and politics' },
  { value: 'beauty_fashion', label: 'Beauty and fashion' },
  { value: 'food_cooking', label: 'Food and cooking' },
  { value: 'fitness_health', label: 'Fitness and health' },
  { value: 'travel_lifestyle', label: 'Travel and lifestyle' },
  { value: 'music_podcasts', label: 'Music and podcasts' },
  { value: 'finance_business', label: 'Finance and business' },
  { value: 'general', label: 'General or not sure' },
] as const;

export type V5Category = (typeof V5_CATEGORIES)[number]['value'];

export const V5_PLAIN_CHECK_LABELS: Record<string, string> = {
  small_screen_readability: 'Readable on a phone',
  visual_hierarchy: 'Clear first thing to look at',
  subject_separation: 'Subject stands out',
  controlled_clutter: 'Busyness feels intentional',
  title_thumbnail_complementarity: 'Picture adds to the title',
  emotional_visual_hook: 'Something specific is happening',
  category_fit: 'Fits beside similar videos',
};
