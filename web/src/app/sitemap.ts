import type { MetadataRoute } from 'next';
import { absoluteUrl } from '../lib/site';

export default function sitemap(): MetadataRoute.Sitemap {
  const pages = [
    { path: '/', priority: 1, changeFrequency: 'weekly' as const },
    { path: '/ab-test', priority: 0.8, changeFrequency: 'monthly' as const },
    { path: '/findings', priority: 0.9, changeFrequency: 'monthly' as const },
    { path: '/methodology', priority: 0.8, changeFrequency: 'monthly' as const },
    { path: '/faq', priority: 0.7, changeFrequency: 'monthly' as const },
    { path: '/privacy', priority: 0.4, changeFrequency: 'yearly' as const },
  ];

  return pages.map((page) => ({
    url: absoluteUrl(page.path),
    lastModified: new Date('2026-07-30'),
    changeFrequency: page.changeFrequency,
    priority: page.priority,
  }));
}
