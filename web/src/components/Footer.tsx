'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';

export function Footer() {
  const pathname = usePathname();
  if (pathname.startsWith('/report')) return null;

  return (
    <footer className="footer">
      <div className="container site-footer-inner">
        <div className="site-footer-copy">
          <p className="text-14 text-mute">
            Eyelicium is a school research project about the split second before
            a click. It reviews visual signals, not guaranteed click-through
            rate, views, or video performance.
          </p>
          <p className="site-footer-credit">
            Created by{' '}
            <a href="https://janpaulfernandez.com">Jan Paul Fernandez</a>
            {' '}at AIM. Follow{' '}
            <a href="https://www.instagram.com/goofffball/" rel="me">
              @goofffball
            </a>
            .
          </p>
        </div>
        <div className="site-footer-links">
          <Link href="/" className="text-14">Review a thumbnail</Link>
          <Link href="/ab-test" className="text-14">Compare A/B</Link>
          <Link href="/findings" className="text-14">What we found</Link>
          <Link href="/methodology" className="text-14">How we got here</Link>
          <Link href="/faq" className="text-14">FAQ</Link>
          <Link href="/privacy" className="text-14">Privacy &amp; data</Link>
          <a className="text-14" href="mailto:jpaul.fernandez18@gmail.com">
            Email Jan Paul
          </a>
        </div>
        <span className="text-14 text-mute site-footer-trademark">
          Not affiliated with YouTube. &ldquo;YouTube&rdquo; is a trademark of Google LLC.
        </span>
      </div>
    </footer>
  );
}
