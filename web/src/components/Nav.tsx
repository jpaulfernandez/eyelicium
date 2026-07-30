'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { BrandMark } from './BrandMark';

const NAV_LINKS = [
  { href: '/', label: 'Review a thumbnail' },
  { href: '/findings', label: 'What we found' },
  { href: '/methodology', label: 'How we got here' },
] as const;

export function Nav() {
  const pathname = usePathname();

  return (
    <header className="nav">
      <div className="container">
        <nav className="nav-inner" aria-label="Main navigation">
          <Link href="/" className="nav-logo">
            <BrandMark className="nav-logo-mark" size={36} />
            <span>
              Eyelicium
              <small>eye meets lure</small>
            </span>
          </Link>
          <div className="nav-links">
            {NAV_LINKS.map((link) => {
              const isActive =
                link.href === '/'
                  ? pathname === '/' ||
                    pathname.startsWith('/score') ||
                    pathname.startsWith('/report') ||
                    pathname.startsWith('/ab-test')
                  : pathname.startsWith(link.href);
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  className={`nav-link${isActive ? ' nav-link-active' : ''}`}
                  aria-current={isActive ? 'page' : undefined}
                >
                  {link.label}
                </Link>
              );
            })}
          </div>
        </nav>
      </div>
    </header>
  );
}
