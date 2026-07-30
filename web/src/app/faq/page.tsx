import type { Metadata } from 'next';
import React from 'react';
import { FAQS } from '../../lib/faq';
import { absoluteUrl } from '../../lib/site';

export const metadata: Metadata = {
  title: 'Frequently asked questions | Eyelicium',
  description:
    'Simple answers about Eyelicium, thumbnail attention, saliency, model limits, privacy, and how to contribute data.',
  alternates: {
    canonical: '/faq',
  },
};

export default function FaqPage() {
  const structuredData = {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    '@id': absoluteUrl('/faq#questions'),
    mainEntity: FAQS.map((item) => ({
      '@type': 'Question',
      name: item.question,
      acceptedAnswer: {
        '@type': 'Answer',
        text: item.answer,
      },
    })),
  };

  return (
    <div className="faq-page">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify(structuredData).replace(/</g, '\\u003c'),
        }}
      />
      <header className="faq-hero">
        <span className="eyebrow">Eyelicium FAQ</span>
        <h1>Short answers about the project</h1>
        <p>
          What the report can tell you, what it cannot tell you, and how the
          research handles your thumbnail.
        </p>
      </header>
      <section className="faq-list" aria-label="Frequently asked questions">
        {FAQS.map((item, index) => (
          <details key={item.question} open={index === 0}>
            <summary>{item.question}</summary>
            <p>{item.answer}</p>
          </details>
        ))}
      </section>
      <aside className="faq-contact">
        <strong>Still curious?</strong>
        <p>
          Email{' '}
          <a href="mailto:jpaul.fernandez18@gmail.com">
            jpaul.fernandez18@gmail.com
          </a>
          .
        </p>
      </aside>
    </div>
  );
}
