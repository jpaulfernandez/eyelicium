import { NextRequest, NextResponse } from 'next/server';

/**
 * Fetch a YouTube thumbnail server-side so users can paste a link instead of
 * uploading a file. Per spec 20.1 (SSRF), only YouTube video IDs / URLs and
 * allowlisted YouTube image hosts are accepted — never arbitrary user URLs.
 */

const VIDEO_ID_RE = /^[A-Za-z0-9_-]{11}$/;
const ALLOWED_IMAGE_HOSTS = new Set(['i.ytimg.com', 'img.youtube.com']);
const MAX_BYTES = 3_000_000;

function extractVideoId(src: string): string | null {
  if (VIDEO_ID_RE.test(src)) return src;
  let url: URL;
  try {
    url = new URL(src);
  } catch {
    return null;
  }
  const host = url.hostname.replace(/^www\.|^m\./, '');
  if (host === 'youtu.be') {
    const id = url.pathname.slice(1).split('/')[0];
    return VIDEO_ID_RE.test(id) ? id : null;
  }
  if (host === 'youtube.com' || host === 'youtube-nocookie.com') {
    const v = url.searchParams.get('v');
    if (v && VIDEO_ID_RE.test(v)) return v;
    const parts = url.pathname.split('/').filter(Boolean);
    if (['shorts', 'embed', 'live', 'v'].includes(parts[0]) && parts[1] && VIDEO_ID_RE.test(parts[1])) {
      return parts[1];
    }
  }
  return null;
}

function allowedImageUrl(src: string): string | null {
  try {
    const url = new URL(src);
    if (url.protocol === 'https:' && ALLOWED_IMAGE_HOSTS.has(url.hostname)) {
      return url.toString();
    }
  } catch {
    // not a URL
  }
  return null;
}

async function fetchImage(url: string): Promise<Response | null> {
  const res = await fetch(url, { redirect: 'error' }).catch(() => null);
  if (!res || !res.ok) return null;
  const type = res.headers.get('content-type') ?? '';
  if (!type.startsWith('image/')) return null;
  const buf = await res.arrayBuffer();
  if (buf.byteLength === 0 || buf.byteLength > MAX_BYTES) return null;
  return new NextResponse(buf, {
    status: 200,
    headers: { 'Content-Type': type, 'Cache-Control': 'public, max-age=3600' },
  });
}

export async function GET(req: NextRequest) {
  const src = req.nextUrl.searchParams.get('src')?.trim();
  if (!src) {
    return NextResponse.json({ error: 'Missing link.' }, { status: 400 });
  }

  const directImage = allowedImageUrl(src);
  if (directImage) {
    const img = await fetchImage(directImage);
    return img ?? NextResponse.json({ error: 'Could not load that image link.' }, { status: 422 });
  }

  const videoId = extractVideoId(src);
  if (!videoId) {
    return NextResponse.json(
      { error: 'Paste a YouTube video link (or 11-character video ID), or an i.ytimg.com image link.' },
      { status: 400 },
    );
  }

  // Prefer the highest-quality thumbnail available for the video.
  for (const name of ['maxresdefault', 'sddefault', 'hqdefault', 'mqdefault']) {
    const img = await fetchImage(`https://i.ytimg.com/vi/${videoId}/${name}.jpg`);
    if (img) return img;
  }

  return NextResponse.json({ error: 'No thumbnail found for that video.' }, { status: 404 });
}
