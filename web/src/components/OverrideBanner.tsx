import React from 'react';

/**
 * Persistent warning shown whenever predictions are on because the release
 * gate was manually bypassed rather than passed.
 *
 * This is deliberately loud and never dismissible: the whole point of the
 * override is to try the interface, and the moment it looks like a normal
 * result it has become the thing the gate exists to prevent.
 */
export function OverrideBanner({ notice }: { notice: string | null | undefined }) {
  if (!notice) return null;

  return (
    <div
      role="status"
      className="card pairing-weak"
      style={{ borderWidth: '2px', borderStyle: 'solid' }}
    >
      <p className="text-16" style={{ fontWeight: 700, marginBottom: '6px' }}>
        ⚠ Test mode — these predictions did not pass quality checks
      </p>
      <p className="text-14">{notice}</p>
    </div>
  );
}
