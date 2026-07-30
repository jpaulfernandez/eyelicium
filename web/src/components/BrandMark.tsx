import React from 'react';

export function BrandMark({
  className = '',
  size = 38,
}: {
  className?: string;
  size?: number;
}) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      aria-hidden="true"
    >
      <path
        className="brand-mark-lure"
        d="M33.6 7.8c-7.2 0-10.2 4.8-8.6 11.6"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <circle className="brand-mark-light" cx="34.5" cy="7.8" r="4.2" />
      <path
        className="brand-mark-eye"
        d="M5.5 28c4.6-7.1 11-10.7 19.2-10.7 8.1 0 14.1 3.6 17.8 10.7-4.5 7.2-10.5 10.7-17.8 10.7C16.7 38.7 10.3 35.2 5.5 28Z"
        fill="currentColor"
      />
      <circle className="brand-mark-iris" cx="24.5" cy="28" r="7.5" />
      <circle className="brand-mark-pupil" cx="24.5" cy="28" r="3.1" />
      <circle className="brand-mark-glint" cx="27.1" cy="25.5" r="1.4" />
    </svg>
  );
}
