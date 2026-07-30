'use client';

import React, { useEffect, useState } from 'react';
import { AlertTriangle, ImageOff } from 'lucide-react';
import type {
  V5ChannelContext,
  V5ChannelThumbnail,
} from '../../lib/api';
import { TypicalityTrack } from './TypicalityTrack';

function safeDirectThumbnail(url: string): string | null {
  try {
    const parsed = new URL(url);
    if (
      parsed.protocol === 'https:' &&
      ['i.ytimg.com', 'img.youtube.com'].includes(parsed.hostname)
    ) {
      return parsed.toString();
    }
  } catch {
    return null;
  }
  return null;
}

function safeVideoId(videoId: string): string | null {
  const value = videoId.trim();
  return /^[A-Za-z0-9_-]{11}$/.test(value) ? value : null;
}

function ChannelThumbnailImage({ item }: { item: V5ChannelThumbnail }) {
  const direct = safeDirectThumbnail(item.thumbnail_url);
  const videoId = safeVideoId(item.video_id);
  const proxied = `/api/thumbnail?src=${encodeURIComponent(
    videoId ?? direct ?? item.video_id,
  )}`;
  const [source, setSource] = useState(proxied);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setSource(proxied);
    setFailed(false);
  }, [proxied]);

  if (failed) {
    return (
      <div
        className="channel-thumbnail-fallback"
        role="img"
        aria-label={`Thumbnail unavailable for ${item.title}`}
      >
        <ImageOff aria-hidden="true" size={20} />
        <span>Thumbnail unavailable</span>
      </div>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={source}
      alt={item.title}
      loading="eager"
      decoding="async"
      referrerPolicy="no-referrer"
      onError={() => {
        if (direct && source !== direct) {
          setSource(direct);
          return;
        }
        setFailed(true);
      }}
    />
  );
}

/**
 * Optional self-comparison against the creator's own recent uploads.
 *
 * Never feeds the score. The fixed review stays reproducible from image, title
 * and category alone, which is why this lives behind its own request.
 */
export function ChannelStrip({
  context,
  onLoad,
  initialChannel,
  pending,
  error,
  previewUrl,
}: {
  context: V5ChannelContext | null;
  onLoad: (channel: string) => void;
  initialChannel: string;
  pending: boolean;
  error: string | null;
  previewUrl: string;
}) {
  const [channel, setChannel] = useState(initialChannel);

  useEffect(() => {
    setChannel(initialChannel);
  }, [initialChannel]);

  if (!context) {
    if (pending && initialChannel.trim()) {
      return (
        <section
          className="v5-channel-strip is-loading"
          aria-labelledby="channel-strip-title"
          aria-live="polite"
        >
          <header className="creator-report-heading">
            <span className="report-section-label">Own channel check · loading separately</span>
            <h2 id="channel-strip-title">Comparing with {initialChannel}</h2>
            <p>
              Your report is ready above. We are loading recent public
              thumbnails without holding up the rest of the analysis.
            </p>
          </header>
          <div className="channel-loading-strip" aria-hidden="true">
            <span />
            <span />
            <span />
            <span />
          </div>
        </section>
      );
    }

    return (
      <section className="v5-channel-strip is-empty" aria-labelledby="channel-strip-title">
        <header className="creator-report-heading">
          <span className="report-section-label">Own channel check · optional</span>
          <h2 id="channel-strip-title">
            Want to compare this thumbnail with your own channel?
          </h2>
          <p>Add your channel and we will show whether this feels familiar or fresh.</p>
        </header>
        <form
          className="v5-channel-form"
          onSubmit={(event) => {
            event.preventDefault();
            if (channel.trim()) onLoad(channel.trim());
          }}
        >
          <label htmlFor="v5-channel">Channel link, handle, or ID</label>
          <div className="v5-channel-controls">
            <input
              id="v5-channel"
              value={channel}
              onChange={(event) => setChannel(event.target.value)}
              placeholder="@yourchannel"
              autoComplete="off"
            />
            <button className="btn btn-secondary" type="submit" disabled={pending}>
              {pending ? 'Checking…' : 'Check my channel'}
            </button>
          </div>
        </form>
        {error && (
          <p className="v5-channel-error" role="status">
            <AlertTriangle aria-hidden="true" size={16} />
            {error}
          </p>
        )}
      </section>
    );
  }

  const familiarityPosition = context.counts?.percentile ?? null;
  // The channel rail is directional: left is fresh, right is familiar. Derive
  // the verdict from that same position so the marker and headline can never
  // contradict each other, including with a cached response from an older API.
  const channelState =
    familiarityPosition === null
      ? 'unknown'
      : familiarityPosition <= 25
        ? 'unusual'
        : 'typical';
  const headline = !context.available || familiarityPosition === null
    ? `We could not finish the check for ${context.label}.`
    : channelState === 'unusual'
      ? `This thumbnail is a fresh visual direction for ${context.label}.`
      : `This thumbnail feels like ${context.label}.`;

  return (
    <section className="v5-channel-strip" aria-labelledby="channel-strip-title">
      <header className="creator-report-heading">
        <span className="report-section-label">Own channel check</span>
        <h2 id="channel-strip-title">{headline}</h2>
        <p>
          See how your thumbnail sits beside the visual style of your recent uploads.
        </p>
      </header>

      <div
        className="filmstrip v5-channel-filmstrip"
        tabIndex={0}
        aria-label="Your recent uploads, most recent first, with the thumbnail being tested pinned first"
      >
        <figure className="filmstrip-item is-draft">
          <div className="channel-thumbnail-media">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={previewUrl} alt="Thumbnail being tested" />
          </div>
          <figcaption>Your thumbnail</figcaption>
        </figure>
        {context.thumbnails?.map((item) => (
          <figure key={item.video_id} className="filmstrip-item">
            <div className="channel-thumbnail-media">
              <ChannelThumbnailImage item={item} />
            </div>
            <figcaption>{item.title}</figcaption>
          </figure>
        ))}
      </div>

      {context.available ? (
        <>
          <TypicalityTrack
            counts={context.counts}
            state={channelState}
            sentence={context.sentence}
            leftLabel="A fresh direction"
            rightLabel="Feels like your channel"
            caption="Further right means the visual patterns are more similar to your recent thumbnails."
          />
        </>
      ) : (
        <p className="v5-channel-note">{context.reason}</p>
      )}
    </section>
  );
}
