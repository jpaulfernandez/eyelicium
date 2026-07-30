import React from 'react';
import {
  Bell,
  Home,
  Menu,
  MoreVertical,
  Play,
  Search,
} from 'lucide-react';
import {
  categoryLabel,
  studyThumbnailsFor,
} from '../lib/studyThumbnails';

function PreviewCard({
  src,
  title,
  highlighted = false,
  compact = false,
}: {
  src: string;
  title: string;
  highlighted?: boolean;
  compact?: boolean;
}) {
  return (
    <article
      className={`yt-video-card${highlighted ? ' is-yours' : ''}${
        compact ? ' is-compact' : ''
      }`}
    >
      <div className="yt-card-image">
        {/* Object URLs and local study assets share this native image surface. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={src} alt={highlighted ? 'Your uploaded thumbnail' : ''} />
        <span className="yt-duration">8:42</span>
        {highlighted && <span className="yt-yours-label">Your thumbnail</span>}
      </div>
      <div className="yt-card-copy">
        <span className="yt-avatar" aria-hidden="true" />
        <div>
          <strong>{title}</strong>
          <span>{highlighted ? 'Your channel' : 'Study-set example'}</span>
          <small>{highlighted ? 'Ready to preview' : '12K views · 3 days ago'}</small>
        </div>
        <MoreVertical aria-hidden="true" size={14} />
      </div>
    </article>
  );
}

export function YouTubePreview({
  src,
  title,
  category,
}: {
  src: string;
  title: string;
  category: string;
}) {
  const label = categoryLabel(category);
  const peers = studyThumbnailsFor(category, title, 4);

  return (
    <section
      className="creator-report-section youtube-context-section"
      aria-labelledby="youtube-context-title"
    >
      <header className="creator-report-heading youtube-context-heading">
        <div>
          <span className="report-section-label">In the feed</span>
          <h1 id="youtube-context-title">How it will look on YouTube</h1>
          <p>
            Your thumbnail changes when it competes at feed size. These previews
            place it beside random {label.toLowerCase()} examples from our test set.
          </p>
        </div>
        <span className="category-swatch">{label} test set</span>
      </header>

      <div className="youtube-device-previews">
        <figure className="youtube-desktop-preview">
          <figcaption>
            <span>Desktop home</span>
            <small>Four-column browsing context</small>
          </figcaption>
          <div className="yt-shell">
            <div className="yt-shell-top" aria-hidden="true">
              <Menu size={15} />
              <span className="yt-wordmark"><i><Play size={9} /></i>YouTube</span>
              <span className="yt-search"><Search size={12} /> Search</span>
              <Bell size={14} />
              <span className="yt-user" />
            </div>
            <div className="yt-shell-body">
              <aside aria-hidden="true">
                <Home size={15} />
                <span />
                <span />
                <span />
              </aside>
              <div className="yt-desktop-grid">
                <PreviewCard
                  src={peers[0]}
                  title={`A ${label.toLowerCase()} video from our study`}
                  compact
                />
                <PreviewCard src={src} title={title} highlighted compact />
                <PreviewCard
                  src={peers[1]}
                  title={`Another ${label.toLowerCase()} visual strategy`}
                  compact
                />
                <PreviewCard
                  src={peers[2]}
                  title={`One more option from the same category`}
                  compact
                />
              </div>
            </div>
          </div>
        </figure>

        <figure className="youtube-mobile-preview">
          <figcaption>
            <span>Mobile home</span>
            <small>Single-column scrolling context</small>
          </figcaption>
          <div className="yt-phone">
            <div className="yt-phone-speaker" aria-hidden="true" />
            <div className="yt-phone-top" aria-hidden="true">
              <span className="yt-wordmark"><i><Play size={8} /></i>YouTube</span>
              <div><Search size={12} /><Bell size={12} /></div>
            </div>
            <div className="yt-phone-feed">
              <PreviewCard src={src} title={title} highlighted />
              <PreviewCard
                src={peers[3]}
                title={`A ${label.toLowerCase()} example from our study`}
              />
            </div>
            <div className="yt-phone-nav" aria-hidden="true">
              <Home size={12} /><span /><span /><span />
            </div>
          </div>
        </figure>
      </div>

      <p className="youtube-preview-note">
        This is a scale and competition preview, not a live YouTube ranking or
        performance forecast.
      </p>
    </section>
  );
}
