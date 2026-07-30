import type { MetadataRoute } from 'next';

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: 'Eyelicium',
    short_name: 'Eyelicium',
    description:
      'A research-informed YouTube thumbnail review with visual attention and design evidence.',
    start_url: '/',
    display: 'standalone',
    background_color: '#f7f1df',
    theme_color: '#183e2b',
    icons: [
      {
        src: '/icon.svg',
        sizes: 'any',
        type: 'image/svg+xml',
      },
    ],
  };
}
