'use client';

import {
  Check,
  Download,
  Monitor,
  RotateCw,
} from 'lucide-react';
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';

import {
  ATTENTION_STUDY,
  BREAK_INTERVAL,
  DESKTOP_MINIMUM_HEIGHT,
  DESKTOP_MINIMUM_WIDTH,
  FIXATION_DURATION_MS,
  MOBILE_MINIMUM_HEIGHT,
  MOBILE_MINIMUM_WIDTH,
  STIMULUS_BY_ID,
  STUDY_SCHEMA_VERSION,
  STUDY_STORAGE_KEY,
  collectDevice,
  createCompletionEvent,
  createStudySession,
  createTrialEvent,
  detectStudyProtocol,
  isViewportCompatible,
  isStudySession,
  type ContentFamiliarity,
  type ParticipantProfile,
  type StoredStudyEvent,
  type StudyEvent,
  type StudySession,
  type SyncStatus,
  type TrialResponse,
  type UsageFrequency,
} from '@/lib/study';

type StudyPhase =
  | 'hydrating'
  | 'intro'
  | 'resume'
  | 'ready'
  | 'fixation'
  | 'trial'
  | 'break'
  | 'complete';

const EMPTY_STIMULUS_ORDER: string[] = [];

function preloadImage(src: string): Promise<boolean> {
  return new Promise((resolve) => {
    const image = new Image();
    image.onload = () => resolve(true);
    image.onerror = () => resolve(false);
    image.src = src;
  });
}

function saveSession(session: StudySession) {
  window.localStorage.setItem(STUDY_STORAGE_KEY, JSON.stringify(session));
}

function syncLabel(events: StoredStudyEvent[]): {
  tone: 'positive' | 'neutral' | 'caution';
  title: string;
  detail: string;
} {
  if (events.length > 0 && events.every((item) => item.syncStatus === 'stored')) {
    return {
      tone: 'positive',
      title: 'Uploaded securely',
      detail: 'Every event is in the private study storage.',
    };
  }
  if (events.some((item) => item.syncStatus === 'error')) {
    return {
      tone: 'caution',
      title: 'Saved on this device',
      detail: 'The upload did not finish. Download the backup or retry before closing.',
    };
  }
  if (events.some((item) => item.syncStatus === 'pending')) {
    return {
      tone: 'neutral',
      title: 'Finishing upload',
      detail: 'Your browser copy is already safe while the upload completes.',
    };
  }
  return {
    tone: 'neutral',
    title: 'Saved on this device',
    detail: 'Remote storage is not configured. Download the JSON backup before closing.',
  };
}

export function StudyClient() {
  const [phase, setPhase] = useState<StudyPhase>('hydrating');
  const [session, setSession] = useState<StudySession | null>(null);
  const [usageFrequency, setUsageFrequency] = useState<UsageFrequency | ''>('');
  const [contentFamiliarity, setContentFamiliarity] = useState<
    ContentFamiliarity | ''
  >('');
  const [consented, setConsented] = useState(false);
  const [viewport, setViewport] = useState({ width: 0, height: 0 });
  const [imagesReady, setImagesReady] = useState(false);
  const [imageLoadError, setImageLoadError] = useState(false);
  const [preloadWaitMs, setPreloadWaitMs] = useState(0);
  const [uploadsInFlight, setUploadsInFlight] = useState(0);
  const requestedPackId = useRef<string | null>(null);
  const requestedMobileVariant = useRef<string | null>(null);
  const revealStartedAt = useRef<number | null>(null);
  const responseLocked = useRef(false);
  const detectedProtocol = detectStudyProtocol(viewport.width, viewport.height);
  const viewportEligible = session
    ? isViewportCompatible(
        session.protocolMode,
        viewport.width,
        viewport.height,
      )
    : detectedProtocol !== null;
  const updateSession = useCallback(
    (updater: (current: StudySession) => StudySession) => {
      setSession((current) => {
        if (!current) return current;
        const next = updater(current);
        saveSession(next);
        return next;
      });
    },
    [],
  );

  const updateEventStatus = useCallback(
    (eventId: string, syncStatus: SyncStatus) => {
      updateSession((current) => ({
        ...current,
        events: current.events.map((storedEvent) =>
          storedEvent.event.eventId === eventId
            ? {
                ...storedEvent,
                syncStatus,
                lastAttemptAt: new Date().toISOString(),
              }
            : storedEvent,
        ),
      }));
    },
    [updateSession],
  );

  const uploadEvent = useCallback(
    async (event: StudyEvent) => {
      setUploadsInFlight((count) => count + 1);
      try {
        const response = await fetch('/api/events', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(event),
          cache: 'no-store',
          keepalive: true,
        });
        const result = (await response.json().catch(() => null)) as {
          stored?: boolean;
          backend?: string;
        } | null;

        if (response.ok && result?.stored === true) {
          updateEventStatus(event.eventId, 'stored');
        } else if (response.ok && result?.backend === 'browser-only') {
          updateEventStatus(event.eventId, 'browser-only');
        } else {
          updateEventStatus(event.eventId, 'error');
        }
      } catch {
        updateEventStatus(event.eventId, 'error');
      } finally {
        setUploadsInFlight((count) => Math.max(0, count - 1));
      }
    },
    [updateEventStatus],
  );

  const flushUploads = useCallback(() => {
    if (!session) return;
    const unsent = session.events.filter(
      (storedEvent) => storedEvent.syncStatus !== 'stored',
    );
    unsent.forEach((storedEvent) => {
      updateEventStatus(storedEvent.event.eventId, 'pending');
      void uploadEvent(storedEvent.event);
    });
  }, [session, updateEventStatus, uploadEvent]);

  useEffect(() => {
    const retryWhenOnline = () => flushUploads();
    window.addEventListener('online', retryWhenOnline);
    return () => window.removeEventListener('online', retryWhenOnline);
  }, [flushUploads]);

  useEffect(() => {
    const search = new URLSearchParams(window.location.search);
    const shouldReset = search.has('reset');
    if (shouldReset) {
      window.localStorage.removeItem(STUDY_STORAGE_KEY);
      search.delete('reset');
      const nextQuery = search.toString();
      window.history.replaceState(
        null,
        '',
        `${window.location.pathname}${nextQuery ? `?${nextQuery}` : ''}${window.location.hash}`,
      );
    }
    requestedPackId.current = search.get('pack');
    requestedMobileVariant.current =
      search.get('variant') ?? search.get('half');

    const updateEligibility = () => {
      setViewport({
        width: Math.round(window.innerWidth),
        height: Math.round(window.innerHeight),
      });
    };
    updateEligibility();
    window.addEventListener('resize', updateEligibility);

    let restored: StudySession | null = null;
    try {
      const raw = window.localStorage.getItem(STUDY_STORAGE_KEY);
      if (!shouldReset && raw) {
        const parsed: unknown = JSON.parse(raw);
        if (isStudySession(parsed)) restored = parsed;
      }
    } catch {
      restored = null;
    }

    setSession(restored);
    if (restored?.completedAt) {
      setPhase('complete');
    } else if (restored) {
      setPhase('resume');
    } else {
      setPhase('intro');
    }

    return () => window.removeEventListener('resize', updateEligibility);
  }, []);

  const currentTrialIndex = session?.responses.length ?? 0;
  const currentGridId =
    session && currentTrialIndex < session.trialOrder.length
      ? session.trialOrder[currentTrialIndex]
      : null;
  const currentStimulusOrder =
    session && currentGridId
      ? session.stimulusOrders[currentGridId] ?? EMPTY_STIMULUS_ORDER
      : EMPTY_STIMULUS_ORDER;
  const nextGridId =
    session && currentTrialIndex + 1 < session.trialOrder.length
      ? session.trialOrder[currentTrialIndex + 1]
      : null;
  const nextStimulusOrder =
    session && nextGridId
      ? session.stimulusOrders[nextGridId] ?? EMPTY_STIMULUS_ORDER
      : EMPTY_STIMULUS_ORDER;

  useEffect(() => {
    if (!currentGridId) return;
    let cancelled = false;
    const startedAt = performance.now();
    setImagesReady(false);
    setImageLoadError(false);

    const currentSources = currentStimulusOrder
      .map((id) => STIMULUS_BY_ID.get(id)?.src)
      .filter((src): src is string => Boolean(src));
    const nextSources = nextStimulusOrder
      .map((id) => STIMULUS_BY_ID.get(id)?.src)
      .filter((src): src is string => Boolean(src));

    void Promise.all(currentSources.map(preloadImage)).then((results) => {
      if (cancelled) return;
      const allLoaded =
        currentSources.length === session?.choiceSetSize &&
        results.every(Boolean);
      setPreloadWaitMs(Math.round(performance.now() - startedAt));
      setImageLoadError(!allLoaded);
      setImagesReady(allLoaded);
    });
    nextSources.forEach((src) => {
      void preloadImage(src);
    });

    return () => {
      cancelled = true;
    };
  }, [
    currentGridId,
    currentStimulusOrder,
    nextStimulusOrder,
    session?.choiceSetSize,
  ]);

  useEffect(() => {
    if (phase !== 'fixation') return;
    const timer = window.setTimeout(() => {
      setPhase('trial');
    }, FIXATION_DURATION_MS);
    return () => window.clearTimeout(timer);
  }, [phase]);

  useLayoutEffect(() => {
    if (phase === 'trial') {
      revealStartedAt.current = performance.now();
      responseLocked.current = false;
    }
  }, [phase]);

  const beginTrial = useCallback(() => {
    if (!imagesReady || !viewportEligible) return;
    window.scrollTo({ top: 0, behavior: 'auto' });
    revealStartedAt.current = null;
    setPhase('fixation');
  }, [imagesReady, viewportEligible]);

  useEffect(() => {
    if (phase !== 'ready') return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.code === 'Space') {
        event.preventDefault();
        beginTrial();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [beginTrial, phase]);

  useEffect(() => {
    const onVisibilityChange = () => {
      if (document.hidden && (phase === 'trial' || phase === 'fixation')) {
        revealStartedAt.current = null;
        responseLocked.current = false;
        setPhase('ready');
      }
    };
    document.addEventListener('visibilitychange', onVisibilityChange);
    return () =>
      document.removeEventListener('visibilitychange', onVisibilityChange);
  }, [phase]);

  useEffect(() => {
    if (!viewportEligible && (phase === 'trial' || phase === 'fixation')) {
      revealStartedAt.current = null;
      responseLocked.current = false;
      setPhase('ready');
    }
  }, [phase, viewportEligible]);

  const startStudy = () => {
    if (
      !consented ||
      !usageFrequency ||
      !contentFamiliarity ||
      !viewportEligible
    ) {
      return;
    }
    const profile: ParticipantProfile = {
      usageFrequency,
      contentFamiliarity,
    };
    const next = createStudySession(
      profile,
      collectDevice(),
      requestedPackId.current,
      requestedMobileVariant.current,
    );
    saveSession(next);
    setSession(next);
    setPhase('ready');
    void uploadEvent(next.events[0].event);
  };

  const continueStudy = () => {
    if (!session) return;
    setPhase(
      session.responses.length > 0 &&
        session.responses.length % BREAK_INTERVAL === 0
        ? 'break'
        : 'ready',
    );
    session.events
      .filter((storedEvent) => storedEvent.syncStatus !== 'stored')
      .forEach((storedEvent) => void uploadEvent(storedEvent.event));
  };

  const recordChoice = (
    selectedStimulusId: string,
    selectedPosition: number,
    inputType: 'pointer' | 'keyboard',
  ) => {
    if (
      !session ||
      phase !== 'trial' ||
      responseLocked.current ||
      revealStartedAt.current === null ||
      !currentGridId
    ) {
      return;
    }
    responseLocked.current = true;

    const occurredAt = new Date().toISOString();
    const response: TrialResponse = {
      trialIndex: session.responses.length,
      packId: session.packId,
      protocolMode: session.protocolMode,
      mobileVariant: session.mobileVariant,
      choiceSetSize: session.choiceSetSize,
      gridId: currentGridId,
      selectedStimulusId,
      selectedPosition,
      stimulusOrder: [...currentStimulusOrder],
      responseTimeMs: Math.max(
        0,
        Math.round(performance.now() - revealStartedAt.current),
      ),
      inputType,
      preloadWaitMs,
      occurredAt,
    };
    const trialEvent = createTrialEvent(session, response);
    let next: StudySession = {
      ...session,
      responses: [...session.responses, response],
      events: [
        ...session.events,
        { event: trialEvent, syncStatus: 'pending' },
      ],
    };

    const isComplete =
      next.responses.length === ATTENTION_STUDY.trialsPerParticipant;
    const eventsToUpload = [trialEvent];
    if (isComplete) {
      const completedAt = new Date().toISOString();
      const completionEvent = createCompletionEvent(next, completedAt);
      next = {
        ...next,
        completedAt,
        events: [
          ...next.events,
          { event: completionEvent, syncStatus: 'pending' },
        ],
      };
      eventsToUpload.push(completionEvent);
    }

    saveSession(next);
    setSession(next);
    setImagesReady(false);
    setPhase(
      isComplete
        ? 'complete'
        : next.responses.length % BREAK_INTERVAL === 0
          ? 'break'
          : 'ready',
    );
    eventsToUpload.forEach((event) => void uploadEvent(event));
  };

  const downloadBackup = () => {
    if (!session) return;
    const exportPayload = {
      exportedAt: new Date().toISOString(),
      schemaVersion: STUDY_SCHEMA_VERSION,
      studyVersion: ATTENTION_STUDY.studyVersion,
      manifest: {
        category: ATTENTION_STUDY.category,
        populationLabel: ATTENTION_STUDY.populationLabel,
        contentLabel: ATTENTION_STUDY.contentLabel,
        trialsPerParticipant: ATTENTION_STUDY.trialsPerParticipant,
        protocolMode: session.protocolMode,
        choiceSetSize: session.choiceSetSize,
        mobileVariant: session.mobileVariant,
        packId: session.packId,
      },
      session: {
        participantId: session.participantId,
        sessionId: session.sessionId,
        packId: session.packId,
        protocolMode: session.protocolMode,
        choiceSetSize: session.choiceSetSize,
        mobileVariant: session.mobileVariant,
        startedAt: session.startedAt,
        completedAt: session.completedAt ?? null,
        profile: session.profile,
        device: session.device,
      },
      events: session.events.map((storedEvent) => storedEvent.event),
      uploadStatus: session.events.map((storedEvent) => ({
        eventId: storedEvent.event.eventId,
        status: storedEvent.syncStatus,
        lastAttemptAt: storedEvent.lastAttemptAt ?? null,
      })),
    };
    const blob = new Blob([JSON.stringify(exportPayload, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `first-look-${session.sessionId}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const orderedStimuli = useMemo(
    () =>
      currentStimulusOrder
        .map((id) => STIMULUS_BY_ID.get(id))
        .filter((stimulus) => Boolean(stimulus)),
    [currentStimulusOrder],
  );

  if (phase === 'hydrating') {
    return (
      <section className="study-app study-centered" aria-live="polite">
        <div className="study-loading-mark" aria-hidden="true" />
        <p>Loading your study session…</p>
      </section>
    );
  }

  if (!viewportEligible && phase !== 'intro' && phase !== 'complete') {
    const desktopSession = session?.protocolMode === 'desktop20';
    return (
      <section className="study-app study-centered">
        <div className="study-card study-device-card">
          <Monitor aria-hidden="true" />
          <p className="eyebrow">Screen setup changed</p>
          <h1>
            {desktopSession
              ? 'Return to a laptop or desktop.'
              : 'Turn your phone upright.'}
          </h1>
          <p className="lede">
            This session must keep all {session?.choiceSetSize ?? 10}{' '}
            thumbnails visible together. Use a{' '}
            {desktopSession
              ? `${DESKTOP_MINIMUM_WIDTH} × ${DESKTOP_MINIMUM_HEIGHT}`
              : `${MOBILE_MINIMUM_WIDTH} × ${MOBILE_MINIMUM_HEIGHT}`}{' '}
            viewport, then continue.
          </p>
        </div>
      </section>
    );
  }

  if (phase === 'intro') {
    const formComplete = Boolean(
      consented &&
        usageFrequency &&
        contentFamiliarity &&
        viewportEligible,
    );
    return (
      <section className="study-app study-intro">
        <header className="study-intro-copy">
          <span className="eyebrow">Eyelicium choice study</span>
          <h1>What catches your eye?</h1>
          <p className="lede">
            Ten quick first reactions help us study the visual hooks that stop
            a scroll, before a title has time to do the work.
          </p>
        </header>

        <form
          className="study-consent"
          onSubmit={(event) => {
            event.preventDefault();
            startStudy();
          }}
        >
          <h2>Two quick questions</h2>

          {!viewportEligible && (
            <div className="study-inline-warning" role="alert">
              <Monitor aria-hidden="true" />
              <p>
                Use a portrait phone at least {MOBILE_MINIMUM_WIDTH} ×{' '}
                {MOBILE_MINIMUM_HEIGHT}, or a laptop at least{' '}
                {DESKTOP_MINIMUM_WIDTH} × {DESKTOP_MINIMUM_HEIGHT}.
              </p>
            </div>
          )}

          <label>
            How often do you watch YouTube?
            <select
              value={usageFrequency}
              onChange={(event) =>
                setUsageFrequency(event.target.value as UsageFrequency)
              }
              required
            >
              <option value="">Choose one</option>
              <option value="daily">Daily</option>
              <option value="several_times_a_week">
                Several times a week
              </option>
              <option value="about_weekly">About weekly</option>
              <option value="less_than_weekly">Less than weekly</option>
            </select>
          </label>

          <label>
            How familiar are you with {ATTENTION_STUDY.contentLabel}?
            <select
              value={contentFamiliarity}
              onChange={(event) =>
                setContentFamiliarity(
                  event.target.value as ContentFamiliarity,
                )
              }
              required
            >
              <option value="">Choose one</option>
              <option value="not_familiar">Not very familiar</option>
              <option value="somewhat_familiar">Somewhat familiar</option>
              <option value="very_familiar">Very familiar</option>
            </select>
          </label>

          <label className="study-checkbox">
            <input
              type="checkbox"
              checked={consented}
              onChange={(event) => setConsented(event.target.checked)}
              required
            />
            <span>I am 18 or older and agree to take part.</span>
          </label>

          <button
            type="submit"
            className="btn btn-primary btn-wide study-start-button"
            disabled={!formComplete}
          >
            Start study
          </button>
        </form>
      </section>
    );
  }

  if (phase === 'resume' && session) {
    return (
      <section className="study-app study-centered">
        <div className="study-card study-resume-card">
          <span className="eyebrow">Session found</span>
          <h1>Continue where you left off.</h1>
          <p className="lede">
            Your browser saved {session.responses.length} of{' '}
            {ATTENTION_STUDY.trialsPerParticipant} rounds on this device.
          </p>
          <div className="study-progress-track" aria-hidden="true">
            <span
              style={{
                width: `${(session.responses.length / ATTENTION_STUDY.trialsPerParticipant) * 100}%`,
              }}
            />
          </div>
          <div className="study-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={continueStudy}
            >
              Continue study
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={downloadBackup}
            >
              <Download size={16} aria-hidden="true" />
              Download current backup
            </button>
          </div>
        </div>
      </section>
    );
  }

  if (phase === 'break' && session) {
    return (
      <section className="study-app study-centered">
        <div className="study-card study-break-card">
          <Check aria-hidden="true" />
          <span className="eyebrow">Short pause</span>
          <h1>{session.responses.length} rounds complete.</h1>
          <p className="lede">
            Rest your eyes for a moment. Continue when you are ready for the
            next set.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setPhase('ready')}
            disabled={!imagesReady}
          >
            {imagesReady ? 'Continue' : 'Preparing the next set…'}
          </button>
        </div>
      </section>
    );
  }

  if (phase === 'ready' && session) {
    return (
      <section className="study-app study-centered">
        <div className="study-trial-progress">
          <span>
            Round {currentTrialIndex + 1} of{' '}
            {ATTENTION_STUDY.trialsPerParticipant}
          </span>
          <div
            className="study-progress-track"
            role="progressbar"
            aria-label="Study progress"
            aria-valuemin={0}
            aria-valuemax={ATTENTION_STUDY.trialsPerParticipant}
            aria-valuenow={currentTrialIndex}
          >
            <span
              style={{
                width: `${(currentTrialIndex / ATTENTION_STUDY.trialsPerParticipant) * 100}%`,
              }}
            />
          </div>
        </div>
        <div className="study-ready-card">
          <div className="study-fixation-mark" aria-hidden="true">
            <span />
            <span />
          </div>
          <p>Rest your eyes on the center mark.</p>
          <h1>Choose the first thumbnail that pulls your attention.</h1>
          <p className="text-mute">
            {session.protocolMode === 'mobile10'
              ? 'Keep your phone upright, then tap Reveal. Tap once as soon as the grid appears.'
              : 'Move your pointer near the center, then press Space. Click once as soon as the grid appears.'}
          </p>
          {imageLoadError ? (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => window.location.reload()}
            >
              <RotateCw size={16} aria-hidden="true" />
              Retry loading images
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-primary study-space-button"
              onClick={beginTrial}
              disabled={!imagesReady}
            >
              {imagesReady ? (
                session.protocolMode === 'mobile10' ? (
                  'Tap to reveal'
                ) : (
                  <>
                    Press <kbd>Space</kbd> to reveal
                  </>
                )
              ) : (
                `Preparing all ${session.choiceSetSize} images…`
              )}
            </button>
          )}
        </div>
      </section>
    );
  }

  if (phase === 'fixation') {
    return (
      <section className="study-app study-fixation-screen" aria-label="Get ready">
        <div
          className="study-fixation-mark study-fixation-mark-large"
          aria-hidden="true"
        >
          <span />
          <span />
        </div>
      </section>
    );
  }

  if (phase === 'trial' && session) {
    return (
      <section
        className={`study-app study-trial${
          session.protocolMode === 'mobile10' ? ' is-mobile' : ''
        }`}
      >
        <h1 className="study-visually-hidden">
          Choose the thumbnail that caught your attention first
        </h1>
        <div className="study-trial-progress study-trial-progress-compact">
          <span>
            Round {currentTrialIndex + 1} of{' '}
            {ATTENTION_STUDY.trialsPerParticipant}
          </span>
          <div className="study-progress-track" aria-hidden="true">
            <span
              style={{
                width: `${(currentTrialIndex / ATTENTION_STUDY.trialsPerParticipant) * 100}%`,
              }}
            />
          </div>
          <span>Choose one</span>
        </div>
        <div
          className={`study-thumbnail-grid${
            session.protocolMode === 'mobile10' ? ' is-mobile' : ''
          }`}
        >
          {orderedStimuli.map((stimulus, index) => (
            <button
              key={stimulus!.id}
              type="button"
              className="study-thumbnail-choice"
              aria-label={`Thumbnail option ${index + 1} of ${session.choiceSetSize}`}
              onPointerDown={(event) => {
                if (event.button === 0) {
                  recordChoice(stimulus!.id, index, 'pointer');
                }
              }}
              onClick={(event) => {
                if (event.detail === 0) {
                  recordChoice(stimulus!.id, index, 'keyboard');
                }
              }}
            >
              {/* Native images let the app preload each fixed choice set before
                  a simultaneous reveal without optimization timing drift. */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={stimulus!.src} alt="" draggable={false} />
            </button>
          ))}
        </div>
      </section>
    );
  }

  if (phase === 'complete' && session) {
    const status = syncLabel(session.events);
    return (
      <section className="study-app study-centered">
        <div className="study-card study-complete-card">
          <div className="study-complete-mark" aria-hidden="true">
            <Check />
          </div>
          <span className="eyebrow">Study complete</span>
          <h1>Thank you for trusting your first reaction.</h1>
          <p className="lede">
            All {ATTENTION_STUDY.trialsPerParticipant} rounds are complete.
            There is no score and no “correct” thumbnail.
          </p>

          <div className={`study-save-status is-${status.tone}`} role="status">
            <span aria-hidden="true" />
            <div>
              <strong>{status.title}</strong>
              <p>{status.detail}</p>
            </div>
          </div>

          <div className="study-actions">
            <button
              type="button"
              className="btn btn-primary"
              onClick={downloadBackup}
            >
              <Download size={16} aria-hidden="true" />
              Download JSON backup
            </button>
            {!session.events.every(
              (storedEvent) => storedEvent.syncStatus === 'stored',
            ) && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={flushUploads}
                disabled={uploadsInFlight > 0}
              >
                <RotateCw size={16} aria-hidden="true" />
                {uploadsInFlight > 0 ? 'Retrying…' : 'Retry upload'}
              </button>
            )}
          </div>
          <p className="study-session-code">
            Anonymous session <code>{session.sessionId.slice(0, 8)}</code>
          </p>
        </div>
      </section>
    );
  }

  return null;
}
