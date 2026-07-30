export const SITE_NAME = 'Eyelicium';
export const SITE_DESCRIPTION =
  'A research-informed YouTube thumbnail review with feed previews, human-choice attention evidence, visual annotations, and category context.';

export const SITE_URL =
  process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, '') ??
  'https://janpaulfernandez.com';

export const CREATOR = {
  name: 'Jan Paul Fernandez',
  email: 'jpaul.fernandez18@gmail.com',
  website: 'https://janpaulfernandez.com',
  instagram: 'https://www.instagram.com/goofffball/',
  affiliation: 'AIM',
} as const;

export function absoluteUrl(path = '/') {
  return new URL(path, `${SITE_URL}/`).toString();
}
