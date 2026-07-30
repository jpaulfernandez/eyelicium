import type { CSSProperties } from 'react';
import type { Metadata } from 'next';
import Link from 'next/link';
import React from 'react';
import {
  ArrowRight,
  ExternalLink,
  Eye,
  Mail,
  Monitor,
  MousePointer2,
  Search,
  Smartphone,
  Sparkles,
} from 'lucide-react';
import { BrandMark } from '../../components/BrandMark';
import { ATTENTION_STUDY } from '../../lib/attentionStudy';

export const metadata: Metadata = {
  title: 'What we found | Eyelicium',
  description:
    'A brief visual story about first-look thumbnail choices, screen position, category cues, and why public views cannot isolate thumbnail performance.',
  alternates: {
    canonical: '/findings',
  },
};

function pct(value: number): string {
  return `${value.toFixed(1)}%`;
}

function EffectPlot() {
  return (
    <figure className="effect-figure findings-effect-figure">
      <figcaption>
        <div>
          <strong>Chosen thumbnail minus the other thumbnails on screen</strong>
          <span>
            Right means the chosen image had more of the measured feature. Left
            means it had less. These are exploratory associations, not causes.
          </span>
        </div>
        <div className="effect-legend" aria-hidden="true">
          <span>Less</span><i /><span>More</span>
        </div>
      </figcaption>
      <div className="effect-axis" aria-hidden="true">
        <span>−0.25</span><span>0</span><span>+0.25</span>
      </div>
      <ol>
        {ATTENTION_STUDY.featureEffects.map((feature) => {
          const width = Math.abs(feature.effect) * 200;
          const left = feature.effect < 0 ? 50 - width : 50;
          return (
            <li key={feature.id}>
              <div>
                <strong>{feature.label}</strong>
                <small>{feature.note}</small>
              </div>
              <div
                className="effect-track"
                role="img"
                aria-label={`${feature.label}: standardized chosen-minus-screen difference ${feature.effect > 0 ? '+' : ''}${feature.effect.toFixed(3)}.`}
              >
                <i className="effect-zero" aria-hidden="true" />
                <span
                  className={feature.effect >= 0 ? 'is-positive' : 'is-negative'}
                  style={{ left: `${left}%`, width: `${width}%` }}
                  aria-hidden="true"
                />
                <b style={{ left: `${Math.max(2, Math.min(98, 50 + feature.effect * 200))}%` }}>
                  {feature.effect > 0 ? '+' : ''}{feature.effect.toFixed(3)}
                </b>
              </div>
            </li>
          );
        })}
      </ol>
    </figure>
  );
}

function PositionGrid({
  device,
}: {
  device: typeof ATTENTION_STUDY.protocols.mobile | typeof ATTENTION_STUDY.protocols.desktop;
}) {
  const isMobile = device.label === 'Mobile';
  const cellCount = isMobile ? 10 : 20;
  const centerCells = isMobile ? new Set([4, 5]) : new Set([7, 12]);

  return (
    <figure className={`story-position-grid is-${isMobile ? 'mobile' : 'desktop'}`}>
      <figcaption>
        {isMobile ? <Smartphone aria-hidden="true" /> : <Monitor aria-hidden="true" />}
        <div>
          <strong>{device.label}</strong>
          <span>{device.grid}</span>
        </div>
      </figcaption>
      <div
        className="story-position-cells"
        role="img"
        aria-label={`${device.label}: center positions were chosen ${pct(device.centerObserved)} of the time, compared with ${pct(device.centerExpected)} expected without a position effect.`}
      >
        {Array.from({ length: cellCount }, (_, index) => (
          <span className={centerCells.has(index) ? 'is-center' : ''} key={index}>
            {index + 1}
          </span>
        ))}
      </div>
      <div className="story-position-reading">
        <span>
          <i style={{ '--position-share': `${device.centerObserved}%` } as CSSProperties} />
          observed {pct(device.centerObserved)}
        </span>
        <small>neutral expectation {pct(device.centerExpected)}</small>
      </div>
    </figure>
  );
}

function ChoiceField() {
  return (
    <figure className="choice-field">
      <figcaption>
        <strong>{ATTENTION_STUDY.sessions.completeChoices} usable choices</strong>
        <span>Each mark represents six first-look selections.</span>
      </figcaption>
      <div aria-hidden="true">
        {Array.from({ length: 55 }, (_, index) => (
          <span
            key={index}
            className={
              index % 11 === 3 || index % 11 === 7 ? 'is-lit' : undefined
            }
          />
        ))}
      </div>
    </figure>
  );
}

const SOURCES = [
  {
    label: 'What YouTube counts as an impression and click-through',
    href: 'https://support.google.com/youtube/answer/9314486?hl=en',
  },
  {
    label: 'YouTube Test & Compare for creator-owned thumbnail evidence',
    href: 'https://support.google.com/youtube/answer/13861714?hl=en',
  },
  {
    label: 'Visual attributes and view-through across 3,745 branded videos',
    href: 'https://www.sciencedirect.com/science/article/pii/S0167923622000914',
  },
  {
    label: 'Five forces that guide attention in visual search',
    href: 'https://www.nature.com/articles/s41562-017-0058',
  },
  {
    label: 'Why visual salience differs from one person to another',
    href: 'https://pmc.ncbi.nlm.nih.gov/articles/PMC6576124/',
  },
] as const;

export default function FindingsPage() {
  const { protocols } = ATTENTION_STUDY;

  return (
    <article className="findings-story">
      <header className="findings-story-hero">
        <div>
          <span className="eyebrow">What we found</span>
          <h1>A thumbnail can stop a scroll. It cannot explain a view.</h1>
          <p className="lede">
            Our hunch was simple: a strong visual hook works like a lure. The
            study made that story more interesting, because the image mattered,
            but the screen, the category, and the viewer mattered too.
          </p>
        </div>
        <div className="findings-lure-map" aria-label="The path from first glance to video performance has several steps">
          <BrandMark size={112} />
          <div>
            <span><Eye size={17} aria-hidden="true" /> notice</span>
            <ArrowRight aria-hidden="true" />
            <span><MousePointer2 size={17} aria-hidden="true" /> choose</span>
            <ArrowRight aria-hidden="true" />
            <span><Sparkles size={17} aria-hidden="true" /> watch</span>
          </div>
          <p>The thumbnail touches the path. It does not control every step.</p>
        </div>
      </header>

      <section className="story-beat story-beat-question">
        <div className="story-beat-number">01</div>
        <div className="story-beat-copy">
          <span className="eyebrow">The question</span>
          <h2>What does the eye choose before the title gets a fair read?</h2>
          <p>
            We showed mixed YouTube thumbnails at once and asked for the first
            one that pulled attention. No score, no “best design,” just a forced
            first choice.
          </p>
        </div>
        <ChoiceField />
      </section>

      <section className="story-beat story-beat-position">
        <div className="story-beat-number">02</div>
        <div className="story-beat-copy">
          <span className="eyebrow">The first surprise</span>
          <h2>Where a thumbnail appeared moved choice more than our image score.</h2>
          <p>
            Center cells were selected more often than a position-neutral
            process would expect. A feed is not a neutral gallery, so a model
            that ignores layout can mistake placement for visual quality.
          </p>
        </div>
        <div className="story-position-pair">
          <PositionGrid device={protocols.mobile} />
          <PositionGrid device={protocols.desktop} />
        </div>
      </section>

      <section className="story-beat story-beat-busy">
        <div className="story-beat-number">03</div>
        <div className="story-beat-copy">
          <span className="eyebrow">The second surprise</span>
          <h2>The first choices were often busier, not cleaner.</h2>
          <p>
            Our literature-based rubric rewarded clear hierarchy and controlled
            clutter. In these first-look grids, chosen images often had more
            competing detail. That does not mean “add clutter.” It means
            attention and tidy design are not the same outcome.
          </p>
        </div>
        <EffectPlot />
      </section>

      <section className="story-beat story-beat-scale">
        <div className="story-beat-number">04</div>
        <div className="story-beat-copy">
          <span className="eyebrow">The bigger test</span>
          <h2>The pixels describe the category better than the performance.</h2>
          <p>
            Across 42,488 public thumbnails, the visual model learned recognizable
            category language. It struggled to explain which videos would beat
            their own channel history. Public views mix topic demand, distribution,
            audience loyalty, timing, title, and thumbnail into one outcome.
          </p>
        </div>
        <div className="model-story-reads">
          <figure>
            <figcaption>
              <span><Search aria-hidden="true" /> What kind of video is this?</span>
              <strong>53.5% exact category</strong>
              <small>74.8% when the correct category may appear in the top two</small>
            </figcaption>
            <div className="model-story-track" aria-hidden="true">
              <i style={{ width: '53.5%' }} />
              <b style={{ left: '74.8%' }} />
            </div>
            <p>Useful as a category suggestion, especially with creator confirmation.</p>
          </figure>
          <figure>
            <figcaption>
              <span><Sparkles aria-hidden="true" /> How will this video perform?</span>
              <strong>R² = 0.003</strong>
              <small>effectively none of the held-out outcome variance explained</small>
            </figcaption>
            <div className="model-story-track is-performance" aria-hidden="true">
              <i style={{ width: '0.3%' }} />
              <b style={{ left: '10%' }} />
            </div>
            <p>The regression exists, but the honest result is near zero.</p>
          </figure>
        </div>
      </section>

      <section className="story-synthesis">
        <div>
          <span className="eyebrow">What the research adds</span>
          <h2>Attention comes from the image and from the person looking.</h2>
        </div>
        <div className="research-thread">
          <p>
            Visual-search research separates bottom-up pull, such as contrast and
            saliency, from top-down guidance, such as goals, experience, scene
            meaning, and learned value. That is why the same thumbnail can feel
            obvious to one viewer and invisible to another.
          </p>
          <p>
            Secondary YouTube research also finds relationships between
            informativeness, visual appeal, and view-through. Those relationships
            are useful clues, not universal recipes. Our category result suggests
            a testable idea: viewers may learn what “tech,” “gaming,” or “food”
            looks like, then bring that expectation to the feed. We have not
            validated that this kind of category priming changes clicks.
          </p>
        </div>
        <blockquote>
          <BrandMark size={52} />
          <p>
            Our working answer: a good thumbnail is a fast, honest visual promise.
            It should be easy enough to decode, specific enough to create curiosity,
            familiar enough to signal the category, and distinct enough to earn a
            second look.
          </p>
          <small>That is a design hypothesis, not a guaranteed performance formula.</small>
        </blockquote>
      </section>

      <section className="findings-cta">
        <div>
          <span className="eyebrow">Help us connect the missing dot</span>
          <h2>Public YouTube data does not include thumbnail CTR.</h2>
          <p>
            If you can share anonymized creator-side impressions, CTR, or Test &
            Compare results, we can test the thumbnail against the outcome it was
            actually designed to influence.
          </p>
        </div>
        <a className="btn btn-primary" href="mailto:jpaul.fernandez18@gmail.com?subject=Eyelicium%20CTR%20volunteer">
          <Mail aria-hidden="true" size={17} />
          Volunteer data
        </a>
      </section>

      <section className="findings-sources">
        <div>
          <span className="eyebrow">Sources we leaned on</span>
          <h2>Read the evidence behind the story</h2>
        </div>
        <ol>
          {SOURCES.map((source, index) => (
            <li key={source.href}>
              <span>{String(index + 1).padStart(2, '0')}</span>
              <a href={source.href} target="_blank" rel="noreferrer">
                {source.label}
                <ExternalLink aria-hidden="true" size={14} />
              </a>
            </li>
          ))}
        </ol>
        <Link href="/methodology" className="findings-method-link">
          See how we got here
          <ArrowRight aria-hidden="true" size={16} />
        </Link>
      </section>
    </article>
  );
}
