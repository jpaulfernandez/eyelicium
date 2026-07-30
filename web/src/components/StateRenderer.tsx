import React from 'react';

export type AppState =
  | 'idle'
  | 'validating'
  | 'space_waking'
  | 'queued'
  | 'running'
  | 'success_predictive'
  | 'success_diagnostic'
  | 'success_abstained'
  | 'insufficient_data'
  | 'unsupported_ood'
  | 'quota_reserve'
  | 'queue_full'
  | 'expired'
  | 'network_error'
  | 'service_failure';

interface StateRendererProps {
  state: AppState;
  /** Human-readable name of the step currently running (spec 19.3: no bare spinner). */
  stepName?: string;
  children?: React.ReactNode;
}

interface StateMessage {
  title: string;
  desc: string;
  isError?: boolean;
  busy?: boolean;
}

const STATE_MESSAGES: Partial<Record<AppState, StateMessage>> = {
  validating: {
    title: 'Checking your input',
    desc: 'Making sure the channel and thumbnail details look right…',
    busy: true,
  },
  space_waking: {
    title: 'Waking up the model',
    desc: 'The scoring service is starting from cold. This usually takes under a minute.',
    busy: true,
  },
  queued: {
    title: 'In line',
    desc: 'Your request is queued and will start shortly.',
    busy: true,
  },
  running: {
    title: 'Working on it',
    desc: 'Analyzing…',
    busy: true,
  },
  insufficient_data: {
    title: 'Not enough history',
    desc: 'This channel does not have enough recent long-form uploads to build a reliable baseline. We need roughly 50 to make a fair comparison.',
    isError: true,
  },
  unsupported_ood: {
    title: "We can't call this one",
    desc: 'This channel or thumbnail is too different from what the model was trained on. Guessing here would be misleading, so we abstain instead.',
    isError: true,
  },
  quota_reserve: {
    title: 'Taking a short break',
    desc: "We've hit our data-collection limit for now. Try again in a little while.",
    isError: true,
  },
  queue_full: {
    title: 'Busy right now',
    desc: 'The service is at capacity. Give it a minute and try again.',
    isError: true,
  },
  expired: {
    title: 'Session expired',
    desc: 'This request took too long or the service restarted. Refresh the page and try again.',
    isError: true,
  },
  network_error: {
    title: 'Connection problem',
    desc: "We couldn't reach the scoring service. Check your connection and try again.",
    isError: true,
  },
  service_failure: {
    title: 'Something broke on our end',
    desc: 'An internal error occurred. It has been logged — please try again.',
    isError: true,
  },
};

export function StateRenderer({ state, stepName, children }: StateRendererProps) {
  const passthrough =
    state === 'idle' ||
    state === 'success_predictive' ||
    state === 'success_diagnostic' ||
    state === 'success_abstained';

  if (passthrough) return <>{children}</>;

  const msg = STATE_MESSAGES[state];
  if (!msg) return null;

  const desc = state === 'running' && stepName ? `Current step: ${stepName}` : msg.desc;

  return (
    <div
      className={`card ${msg.isError ? 'pairing-weak' : ''}`}
      style={{ textAlign: 'center', padding: '40px 32px' }}
      role="status"
      aria-live="polite"
    >
      {msg.busy && (
        <div className="spinner" style={{ margin: '0 auto 16px' }} aria-hidden="true" />
      )}
      <h3 className="text-28" style={{ marginBottom: '8px' }}>{msg.title}</h3>
      <p className="text-16" style={{ color: msg.isError ? 'var(--ink)' : 'var(--mute)', maxWidth: '480px', margin: '0 auto' }}>
        {desc}
      </p>
    </div>
  );
}
