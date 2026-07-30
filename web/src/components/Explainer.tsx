import React from 'react';

interface ExplainerProps {
  /** The question the disclosure answers, e.g. "What does this mean?" */
  question: string;
  children: React.ReactNode;
  defaultOpen?: boolean;
}

/** A plain-language disclosure used to explain interpretations and their basis. */
export function Explainer({ question, children, defaultOpen }: ExplainerProps) {
  return (
    <details className="explainer" open={defaultOpen}>
      <summary>{question}</summary>
      <div className="explainer-body">{children}</div>
    </details>
  );
}
