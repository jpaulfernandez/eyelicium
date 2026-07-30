import type { Metadata } from 'next';
import Link from 'next/link';
import React from 'react';
import {
  ArrowDown,
  ArrowRight,
  BarChart3,
  BookOpen,
  Brain,
  Check,
  Database,
  Eye,
  Images,
  Layers3,
  Mail,
  Monitor,
  MousePointer2,
  ScanSearch,
  Smartphone,
  Sparkles,
  Target,
  Users,
} from 'lucide-react';
import { BrandMark } from '../../components/BrandMark';

export const metadata: Metadata = {
  title: 'How we got here | Eyelicium',
  description:
    'The brief, visual path from thumbnail curiosity to data collection, visual measurements, supervised models, a first-choice survey, and the current Eyelicium report.',
  alternates: {
    canonical: '/methodology',
  },
};

const JOURNEY = [
  ['why', 'Our why'],
  ['collection', 'Data collection'],
  ['rubric', 'Reading the research'],
  ['first-pass', 'The unlabeled pass'],
  ['performance', 'The performance model'],
  ['survey', 'The choice study'],
  ['current-model', 'The current model'],
  ['app', 'How the app works'],
  ['next', 'What comes next'],
] as const;

const RUBRICS = [
  ['Readable on a phone', 20],
  ['Clear visual hierarchy', 15],
  ['Subject separation', 15],
  ['Controlled clutter', 15],
  ['Picture adds to title', 20],
  ['Specific visual hook', 10],
  ['Category fit', 5],
] as const;

function SectionHeading({
  number,
  eyebrow,
  title,
  children,
}: {
  number: string;
  eyebrow: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <header className="journey-section-heading">
      <span>{number}</span>
      <div>
        <p>{eyebrow}</p>
        <h2>{title}</h2>
        <div>{children}</div>
      </div>
    </header>
  );
}

function GateFigure() {
  return (
    <figure className="gate-figure">
      <figcaption>
        <strong>The line we promised not to move</strong>
        <span>
          Macro channel AUC, where 0.50 is chance and 1.00 is perfect ordering.
        </span>
      </figcaption>
      <div className="gate-track" role="img" aria-label="The supervised model measured 0.5486 against a release gate of 0.58 and a chance baseline of 0.50.">
        <span className="gate-chance" style={{ left: '50%' }}>
          <i />
          chance
          <b>0.50</b>
        </span>
        <span className="gate-result" style={{ left: '54.86%' }}>
          <i />
          measured
          <b>0.5486</b>
        </span>
        <span className="gate-threshold" style={{ left: '58%' }}>
          <i />
          gate
          <b>0.58</b>
        </span>
      </div>
      <p>
        The signal was real, but too weak to tell a creator which thumbnail
        would perform better. We kept the measurement work and dropped the
        prediction claim.
      </p>
    </figure>
  );
}

function SurveyGrid() {
  const images = ['0002', '0120', '0201', '0275', '0314', '0412'];
  return (
    <figure className="survey-grid-figure">
      <figcaption>
        <span><MousePointer2 aria-hidden="true" /> One prompt</span>
        <strong>Choose the first thumbnail that pulls your attention.</strong>
      </figcaption>
      <div>
        {images.map((image, index) => (
          <span className={index === 4 ? 'is-picked' : ''} key={image}>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={`/study-thumbnails/stimulus-${image}.webp`} alt="" />
            {index === 4 && <i><Check aria-hidden="true" size={14} /> first choice</i>}
          </span>
        ))}
      </div>
      <p>
        Every selected image became one label. Every other image shown in that
        same grid became an observed alternative.
      </p>
    </figure>
  );
}

function CurrentModelFigure() {
  return (
    <figure className="current-model-figure">
      <figcaption>
        <strong>A small shared model with two questions</strong>
        <span>All preprocessing is fitted inside each training fold.</span>
      </figcaption>
      <div className="model-inputs">
        <div>
          <Images aria-hidden="true" />
          <span>Image meaning</span>
          <strong>512 CLIP values</strong>
          <small>compressed to 32</small>
        </div>
        <div>
          <BookOpen aria-hidden="true" />
          <span>Title meaning</span>
          <strong>512 CLIP values</strong>
          <small>compressed to 32</small>
        </div>
        <div>
          <ScanSearch aria-hidden="true" />
          <span>Visible structure</span>
          <strong>35 measurements</strong>
          <small>saliency, text, faces, color, title</small>
        </div>
      </div>
      <ArrowDown aria-hidden="true" className="model-flow-arrow" />
      <div className="model-trunk">
        <span>96 hidden units</span>
        <ArrowRight aria-hidden="true" />
        <strong>48-unit shared bottleneck</strong>
        <small>20% dropout</small>
      </div>
      <div className="model-heads">
        <article>
          <Target aria-hidden="true" />
          <span>Category head</span>
          <strong>What kind of video is this?</strong>
          <small>class-weighted cross-entropy</small>
        </article>
        <article>
          <BarChart3 aria-hidden="true" />
          <span>Performance head</span>
          <strong>How far above channel history?</strong>
          <small>Huber regression</small>
        </article>
      </div>
      <dl>
        <div><dt>Evaluation</dt><dd>5 channel-grouped folds</dd></div>
        <div><dt>Repeats</dt><dd>3 random seeds</dd></div>
        <div><dt>Training</dt><dd>25 epochs, batch 512</dd></div>
        <div><dt>Learning rate</dt><dd>0.001</dd></div>
      </dl>
    </figure>
  );
}

export default function MethodologyPage() {
  return (
    <div className="journey-page">
      <header className="journey-hero">
        <div>
          <span className="eyebrow">How we got here</span>
          <h1>Thumbnails and our subconscious mind.</h1>
          <p className="lede">
            A curiosity about mindless scrolling became a measurement project,
            a failed performance predictor, a human-choice study, and finally a
            more honest way to review what an image is asking the eye to do.
          </p>
        </div>
        <div className="journey-hero-art" aria-hidden="true">
          <BrandMark size={176} />
          <span>look</span>
          <i />
          <span>lure</span>
          <i />
          <span>learn</span>
        </div>
      </header>

      <div className="journey-shell">
        <aside className="journey-toc">
          <span>Follow the thread</span>
          <ol>
            {JOURNEY.map(([id, label], index) => (
              <li key={id}>
                <a href={`#${id}`}>
                  <b>{String(index + 1).padStart(2, '0')}</b>
                  {label}
                </a>
              </li>
            ))}
          </ol>
        </aside>

        <article className="journey-article">
          <section id="why" className="journey-section">
            <SectionHeading
              number="01"
              eyebrow="Our why"
              title="Why spend hours on an image that search cannot read like a title?"
            >
              <p>
                Creators polish thumbnails because the feed is a visual contest.
                A viewer can react to a face, color, object, or unresolved moment
                before they finish reading. We wanted to know what makes that
                visual hook work, and whether it leaves a measurable trace in
                video performance.
              </p>
            </SectionHeading>
            <div className="why-question-flow" aria-label="The research questions">
              <div><Eye aria-hidden="true" /><span>What gets noticed?</span></div>
              <ArrowRight aria-hidden="true" />
              <div><MousePointer2 aria-hidden="true" /><span>What gets chosen?</span></div>
              <ArrowRight aria-hidden="true" />
              <div><BarChart3 aria-hidden="true" /><span>What performs?</span></div>
            </div>
            <p className="journey-note">
              “Notice,” “choose,” and “perform” sound similar. The project taught
              us that they are three different research questions.
            </p>
          </section>

          <section id="collection" className="journey-section">
            <SectionHeading
              number="02"
              eyebrow="Data collection"
              title="We started with public YouTube evidence."
            >
              <p>
                We collected long-form video metadata and downloaded thumbnail
                images across categories. For performance analysis, views were
                adjusted for video age and compared only within the same channel.
                This reduced audience-size differences, but it could not reveal
                private click-through rate.
              </p>
            </SectionHeading>
            <div className="collection-story-flow">
              <div><Database aria-hidden="true" /><strong>Public API</strong><span>category, channel, title, views, date</span></div>
              <ArrowRight aria-hidden="true" />
              <div><Images aria-hidden="true" /><strong>42,488 images</strong><span>cached at a consistent thumbnail size</span></div>
              <ArrowRight aria-hidden="true" />
              <div><Layers3 aria-hidden="true" /><strong>Within-channel target</strong><span>age-adjusted views above or below history</span></div>
            </div>
            <div className="data-boundary">
              <span>What public data gives us</span>
              <strong>Views, not impressions or CTR</strong>
              <p>
                Views are downstream of recommendation exposure, topic, timing,
                audience, title, and the thumbnail. They are a noisy proxy for
                the click itself.
              </p>
            </div>
          </section>

          <section id="rubric" className="journey-section">
            <SectionHeading
              number="03"
              eyebrow="Reading the research"
              title="We translated design and psychology into seven visible checks."
            >
              <p>
                We reviewed visual-attention research, Gestalt principles,
                processing fluency, thumbnail studies, and practitioner guidance.
                Then we turned recurring ideas into a fixed rubric that could be
                inspected rather than treated as intuition.
              </p>
            </SectionHeading>
            <figure className="rubric-orbit">
              <figcaption>
                <Brain aria-hidden="true" />
                <div>
                  <strong>The seven-check rubric</strong>
                  <span>Weights are declared, not learned from performance.</span>
                </div>
              </figcaption>
              <ol>
                {RUBRICS.map(([label, weight], index) => (
                  <li key={label}>
                    <span>{String(index + 1).padStart(2, '0')}</span>
                    <strong>{label}</strong>
                    <i><b style={{ width: `${weight * 4}%` }} /></i>
                    <small>{weight}%</small>
                  </li>
                ))}
              </ol>
            </figure>
          </section>

          <section id="first-pass" className="journey-section">
            <SectionHeading
              number="04"
              eyebrow="The unlabeled pass"
              title="First, we tried reading the pixels without asking people."
            >
              <p>
                This was not truly unsupervised training. It was a label-free
                measurement system: fixed computer-vision and semantic models
                measured the image, then reference percentiles described how
                typical or strong each trait looked.
              </p>
            </SectionHeading>
            <div className="unlabeled-stack">
              <div><span>01</span><strong>Spectral-residual saliency</strong><p>Where contrast concentrates and how many focal regions compete.</p></div>
              <div><span>02</span><strong>Text and face detection</strong><p>PPOCR-style text regions, YuNet face boxes, and timestamp collisions.</p></div>
              <div><span>03</span><strong>CLIP and OCR meaning</strong><p>Image-title alignment, visual-hook prompts, visible words, and duplication.</p></div>
              <div><span>04</span><strong>Reference percentiles</strong><p>Compare the measurements with similar thumbnails, then apply the fixed rubric.</p></div>
            </div>
            <p className="journey-note is-green">
              This route can describe a thumbnail. Without an outcome label, it
              cannot learn what people click or what performs.
            </p>
          </section>

          <section id="performance" className="journey-section">
            <SectionHeading
              number="05"
              eyebrow="The supervised performance model"
              title="Then we gave the model an outcome and a gate."
            >
              <p>
                Logistic regression and a small LightGBM model learned from image
                and title measurements. Training used five channel-grouped folds,
                so one creator could not appear in both train and test data. The
                question was whether the model could order better and worse videos
                within the same channel.
              </p>
            </SectionHeading>
            <GateFigure />
            <div className="parameter-row">
              <div><span>Primary model</span><strong>Logistic regression</strong><small>C = 0.25, LBFGS, 2,000 max iterations</small></div>
              <div><span>Nonlinear check</span><strong>LightGBM</strong><small>180 trees, 7 leaves, depth 3</small></div>
              <div><span>Validation</span><strong>GroupKFold</strong><small>5 folds grouped by channel</small></div>
            </div>
          </section>

          <section id="survey" className="journey-section">
            <SectionHeading
              number="06"
              eyebrow="The choice study"
              title="Views were not enough, so we asked for the first choice directly."
            >
              <p>
                We built a second app that shows randomized thumbnail grids on
                mobile and desktop. A tap labels the chosen image and preserves the
                alternatives it competed against. The attention model controls for
                category and screen position, then learns a separate choice pattern
                for each device.
              </p>
            </SectionHeading>
            <div className="survey-method-grid">
              <SurveyGrid />
              <div className="survey-protocols">
                <article>
                  <Smartphone aria-hidden="true" />
                  <span>Mobile protocol</span>
                  <strong>2 × 5 grid</strong>
                  <small>one choice among 10</small>
                </article>
                <article>
                  <Monitor aria-hidden="true" />
                  <span>Desktop protocol</span>
                  <strong>5 × 4 grid</strong>
                  <small>one choice among 20</small>
                </article>
                <article>
                  <Users aria-hidden="true" />
                  <span>Training unit</span>
                  <strong>Complete choice set</strong>
                  <small>selected image plus every shown alternative</small>
                </article>
              </div>
            </div>
          </section>

          <section id="current-model" className="journey-section">
            <SectionHeading
              number="07"
              eyebrow="The current model"
              title="One shared representation, two supervised questions."
            >
              <p>
                We combined frozen image and title meaning with visible structure.
                A small neural network learns an official YouTube category and a
                continuous channel-relative performance target at the same time.
                The category task works as useful semantic supervision. The
                performance task remains weak.
              </p>
            </SectionHeading>
            <CurrentModelFigure />
            <div className="quiet-scorecard" aria-label="Held-out model results">
              <div>
                <span>Category</span>
                <strong>53.5% exact</strong>
                <small>74.8% top two, macro F1 0.564</small>
              </div>
              <div>
                <span>Performance regression</span>
                <strong>R² 0.003</strong>
                <small>53.3% within-channel pair ordering</small>
              </div>
              <div>
                <span>First-look attention</span>
                <strong>small lift</strong>
                <small>mobile clearer than desktop after position control</small>
              </div>
            </div>
          </section>

          <section id="app" className="journey-section">
            <SectionHeading
              number="08"
              eyebrow="How the app works"
              title="The report turns every model into something you can inspect."
            >
              <p>
                Eyelicium keeps feed context, attention, design measurements,
                category language, and channel familiarity separate. It does not
                collapse them into a single claim about future clicks.
              </p>
            </SectionHeading>
            <ol className="app-flow">
              <li><span>01</span><Images aria-hidden="true" /><strong>Upload</strong><p>Add the final crop, title, and category.</p></li>
              <li><span>02</span><Monitor aria-hidden="true" /><strong>Place</strong><p>See it inside desktop and mobile feed mockups.</p></li>
              <li><span>03</span><Eye aria-hidden="true" /><strong>Inspect</strong><p>Read saliency, subject, text, face, and safe-area marks.</p></li>
              <li><span>04</span><Sparkles aria-hidden="true" /><strong>Revise</strong><p>Use the strongest and weakest checks as the next edit.</p></li>
            </ol>
            <Link href="/" className="btn btn-primary">
              Review a thumbnail
              <ArrowRight aria-hidden="true" size={16} />
            </Link>
          </section>

          <section id="next" className="journey-section journey-next">
            <SectionHeading
              number="09"
              eyebrow="What comes next"
              title="The missing outcome is creator-owned CTR."
            >
              <p>
                We can improve the attention sample, test stronger device-specific
                features, and validate category priming. The biggest step is
                simpler: compare thumbnail measurements with real impressions,
                click-through rate, and YouTube Test & Compare results.
              </p>
            </SectionHeading>
            <div className="next-steps-list">
              <span>More balanced first-choice data</span>
              <span>Creator-owned CTR and impression logs</span>
              <span>Replication on fresh thumbnail sets</span>
              <span>Category-priming experiments</span>
            </div>
            <div className="journey-volunteer">
              <div>
                <Mail aria-hidden="true" />
                <p>
                  Have creator-side data or want to volunteer for the next study?
                  We will keep shared data scoped, anonymized, and clearly
                  separated from public results.
                </p>
              </div>
              <a
                className="btn btn-secondary"
                href="mailto:jpaul.fernandez18@gmail.com?subject=Eyelicium%20research%20volunteer"
              >
                jpaul.fernandez18@gmail.com
              </a>
            </div>
          </section>
        </article>
      </div>
    </div>
  );
}
