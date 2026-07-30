'use client';

import React, { useId, useState } from 'react';

/**
 * Minimal accessible tab set.
 *
 * Used to separate the plain-English reading of a result from the raw numbers
 * behind it, so neither audience has to wade through the other's view.
 * Implements the WAI-ARIA tabs pattern: roving tabindex, arrow-key navigation,
 * and only the selected panel in the accessibility tree.
 */

export interface TabDefinition {
  id: string;
  label: string;
  content: React.ReactNode;
}

export function Tabs({
  tabs,
  initialId,
  ariaLabel,
}: {
  tabs: TabDefinition[];
  initialId?: string;
  ariaLabel: string;
}) {
  const [active, setActive] = useState(initialId ?? tabs[0]?.id);
  const baseId = useId();

  if (tabs.length === 0) return null;
  const activeIndex = Math.max(0, tabs.findIndex((t) => t.id === active));

  const onKeyDown = (event: React.KeyboardEvent) => {
    const delta = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
    if (delta === 0) return;
    event.preventDefault();
    // Wrap around, matching the expected behaviour of a tab list.
    const next = (activeIndex + delta + tabs.length) % tabs.length;
    setActive(tabs[next].id);
    document.getElementById(`${baseId}-tab-${tabs[next].id}`)?.focus();
  };

  return (
    <div>
      <div role="tablist" aria-label={ariaLabel} className="tablist" onKeyDown={onKeyDown}>
        {tabs.map((tab, index) => {
          const selected = tab.id === tabs[activeIndex].id;
          return (
            <button
              key={tab.id}
              id={`${baseId}-tab-${tab.id}`}
              role="tab"
              type="button"
              aria-selected={selected}
              aria-controls={`${baseId}-panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              className={`tab ${selected ? 'tab-active' : ''}`}
              onClick={() => setActive(tab.id)}
            >
              {tab.label}
            </button>
          );
        })}
      </div>

      {tabs.map((tab) => (
        <div
          key={tab.id}
          id={`${baseId}-panel-${tab.id}`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${tab.id}`}
          hidden={tab.id !== tabs[activeIndex].id}
          tabIndex={0}
          style={{ paddingTop: '20px' }}
        >
          {tab.id === tabs[activeIndex].id && tab.content}
        </div>
      ))}
    </div>
  );
}
