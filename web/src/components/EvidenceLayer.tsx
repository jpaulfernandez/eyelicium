import React, { ReactNode } from 'react';
import { CheckCircle2, CircleSlash2, Info } from 'lucide-react';

type LayerTone = 'rubric' | 'context' | 'prediction';

interface EvidenceLayerProps {
  tone: LayerTone;
  label: string;
  title: string;
  description: string;
  available: boolean;
  source?: string;
  children?: ReactNode;
}

export function EvidenceLayer({
  tone,
  label,
  title,
  description,
  available,
  source,
  children,
}: EvidenceLayerProps) {
  const StatusIcon = available ? CheckCircle2 : CircleSlash2;

  return (
    <section className={`evidence-layer evidence-layer-${tone}`}>
      <header className="evidence-layer-header">
        <div>
          <span className={`evidence-chip evidence-chip-${tone}`}>
            <Info aria-hidden="true" size={13} />
            {label}
          </span>
          <h2 className="section-title">{title}</h2>
          <p className="section-intro">{description}</p>
        </div>
        <div className={`availability availability-${available ? 'ready' : 'withheld'}`}>
          <StatusIcon aria-hidden="true" size={16} />
          {available ? 'Available' : 'Unavailable'}
        </div>
      </header>
      {children}
      {source && <p className="evidence-source">Source: {source}</p>}
    </section>
  );
}
