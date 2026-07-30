import React from 'react';

export const metadata = {
  title: 'Privacy and data | Eyelicium',
  description: 'What Eyelicium processes, retains, and reads from public YouTube data.',
  alternates: {
    canonical: '/privacy',
  },
};

export default function PrivacyPage() {
  return (
    <div className="analysis-page">
      <header className="page-header">
        <span className="eyebrow">Privacy and data</span>
        <h1>Your draft is measured, answered, and discarded</h1>
        <p className="lede">
          Eyelicium needs an image, title, and channel context to run a review. It does
          not need to build a library of user drafts.
        </p>
      </header>

      <section className="method-section">
        <div>
          <h2>Request data</h2>
          <p className="section-intro">
            Uploaded images, titles, and computed draft features live in memory for the request
            and are not written to persistent storage. Inputs are not used to train or fine-tune
            models.
          </p>
        </div>
        <div>
          <h2>Public channel data</h2>
          <p className="section-intro">
            Channel assessment reads public YouTube metadata and thumbnails. Eyelicium does not
            request OAuth access, owner analytics, click-through rate, or A/B-test exports.
          </p>
        </div>
        <div>
          <h2>Rate limiting</h2>
          <p className="section-intro">
            The proxy reduces an IP address to its network prefix and hashes it before forwarding
            a request. The hash is used for abuse protection, not user identification.
          </p>
        </div>
        <div>
          <h2>Deletion</h2>
          <p className="section-intro">
            Because submitted drafts are not retained after the response, there is no stored
            draft to delete. Questions can be sent to{' '}
            <a href="mailto:jpaul.fernandez18@gmail.com">jpaul.fernandez18@gmail.com</a>.
          </p>
        </div>
      </section>
    </div>
  );
}
