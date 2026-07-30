import manifestJson from '@/data/study-manifest.json';

export const STUDY_SCHEMA_VERSION = 4;
export const FIXATION_DURATION_MS = 650;
export const BREAK_INTERVAL = 5;
export const DESKTOP_MINIMUM_WIDTH = 900;
export const DESKTOP_MINIMUM_HEIGHT = 620;
export const MOBILE_MINIMUM_WIDTH = 360;
export const MOBILE_MINIMUM_HEIGHT = 640;

export type StudyProtocolMode = 'desktop20' | 'mobile10';
export type MobileVariant = 'a' | 'b';

export type UsageFrequency =
  | 'daily'
  | 'several_times_a_week'
  | 'about_weekly'
  | 'less_than_weekly';

export type ContentFamiliarity =
  | 'not_familiar'
  | 'somewhat_familiar'
  | 'very_familiar';

export type ParticipantProfile = {
  usageFrequency: UsageFrequency;
  contentFamiliarity: ContentFamiliarity;
};

export type StudyDevice = {
  viewportWidth: number;
  viewportHeight: number;
  screenWidth: number;
  screenHeight: number;
  devicePixelRatio: number;
  touchCapable: boolean;
  timezone: string;
};

export type StudyStimulus = {
  id: string;
  src: string;
  category: string;
};

export type StudyCategory = {
  id: string;
  label: string;
};

export type StudyGrid = {
  id: string;
  stimulusIds: string[];
  mobileVariants: Record<MobileVariant, string[]>;
};

export type StudyPack = {
  id: string;
  gridIds: string[];
};

export type StudyProtocolDefinition = {
  choiceSetSize: number;
  recommendedParticipants: number;
  variants: string[];
};

export type StudyManifest = {
  schemaVersion: number;
  studyVersion: string;
  category: string;
  populationLabel: string;
  contentLabel: string;
  categories: StudyCategory[];
  gridSize: number;
  gridCount: number;
  trialsPerParticipant: number;
  targetJudgmentsPerStimulus: number;
  protocols: Record<StudyProtocolMode, StudyProtocolDefinition>;
  stimuli: StudyStimulus[];
  grids: StudyGrid[];
  packs: StudyPack[];
};

export type StudyEventType =
  | 'session_started'
  | 'trial_completed'
  | 'session_completed';

export type StudyEvent = {
  schemaVersion: number;
  studyVersion: string;
  participantId: string;
  sessionId: string;
  eventId: string;
  eventType: StudyEventType;
  occurredAt: string;
  payload: Record<string, unknown>;
};

export type SyncStatus = 'pending' | 'stored' | 'browser-only' | 'error';

export type StoredStudyEvent = {
  event: StudyEvent;
  syncStatus: SyncStatus;
  lastAttemptAt?: string;
};

export type TrialResponse = {
  trialIndex: number;
  packId: string;
  protocolMode: StudyProtocolMode;
  mobileVariant: MobileVariant | null;
  choiceSetSize: number;
  gridId: string;
  selectedStimulusId: string;
  selectedPosition: number;
  stimulusOrder: string[];
  responseTimeMs: number;
  inputType: 'pointer' | 'keyboard';
  preloadWaitMs: number;
  occurredAt: string;
};

export type StudySession = {
  schemaVersion: number;
  studyVersion: string;
  participantId: string;
  sessionId: string;
  packId: string;
  protocolMode: StudyProtocolMode;
  mobileVariant: MobileVariant | null;
  choiceSetSize: number;
  startedAt: string;
  completedAt?: string;
  profile: ParticipantProfile;
  device: StudyDevice;
  trialOrder: string[];
  stimulusOrders: Record<string, string[]>;
  responses: TrialResponse[];
  events: StoredStudyEvent[];
};

export const ATTENTION_STUDY = manifestJson as StudyManifest;
export const STUDY_STORAGE_KEY = `first-look:${ATTENTION_STUDY.studyVersion}`;

export const STIMULUS_BY_ID = new Map(
  ATTENTION_STUDY.stimuli.map((stimulus) => [stimulus.id, stimulus]),
);

export const GRID_BY_ID = new Map(
  ATTENTION_STUDY.grids.map((grid) => [grid.id, grid]),
);

export const PACK_BY_ID = new Map(
  ATTENTION_STUDY.packs.map((pack) => [pack.id, pack]),
);

export function detectStudyProtocol(
  viewportWidth: number,
  viewportHeight: number,
): StudyProtocolMode | null {
  if (
    viewportWidth >= DESKTOP_MINIMUM_WIDTH &&
    viewportHeight >= DESKTOP_MINIMUM_HEIGHT
  ) {
    return 'desktop20';
  }
  if (
    viewportWidth >= MOBILE_MINIMUM_WIDTH &&
    viewportHeight >= MOBILE_MINIMUM_HEIGHT
  ) {
    return 'mobile10';
  }
  return null;
}

export function isViewportCompatible(
  protocolMode: StudyProtocolMode,
  viewportWidth: number,
  viewportHeight: number,
): boolean {
  if (protocolMode === 'desktop20') {
    return (
      viewportWidth >= DESKTOP_MINIMUM_WIDTH &&
      viewportHeight >= DESKTOP_MINIMUM_HEIGHT
    );
  }
  return (
    viewportWidth >= MOBILE_MINIMUM_WIDTH &&
    viewportHeight >= MOBILE_MINIMUM_HEIGHT
  );
}

export function getGridStimulusIds(
  grid: StudyGrid,
  protocolMode: StudyProtocolMode,
  mobileVariant: MobileVariant | null,
): string[] {
  if (protocolMode === 'desktop20') return grid.stimulusIds;
  if (!mobileVariant) {
    throw new Error('A mobile study session requires a presentation variant.');
  }
  return grid.mobileVariants[mobileVariant];
}

function hashSeed(value: string): () => number {
  let hash = 1779033703 ^ value.length;
  for (let index = 0; index < value.length; index += 1) {
    hash = Math.imul(hash ^ value.charCodeAt(index), 3432918353);
    hash = (hash << 13) | (hash >>> 19);
  }
  return () => {
    hash = Math.imul(hash ^ (hash >>> 16), 2246822507);
    hash = Math.imul(hash ^ (hash >>> 13), 3266489909);
    return (hash ^= hash >>> 16) >>> 0;
  };
}

function seededRandom(seed: string): () => number {
  let value = hashSeed(seed)();
  return () => {
    value += 0x6d2b79f5;
    let result = value;
    result = Math.imul(result ^ (result >>> 15), result | 1);
    result ^= result + Math.imul(result ^ (result >>> 7), result | 61);
    return ((result ^ (result >>> 14)) >>> 0) / 4294967296;
  };
}

export function seededShuffle<T>(values: readonly T[], seed: string): T[] {
  const result = [...values];
  const random = seededRandom(seed);
  for (let index = result.length - 1; index > 0; index -= 1) {
    const swapIndex = Math.floor(random() * (index + 1));
    [result[index], result[swapIndex]] = [result[swapIndex], result[index]];
  }
  return result;
}

function choosePack(sessionId: string, requestedPackId?: string | null): StudyPack {
  const requested = requestedPackId
    ? PACK_BY_ID.get(requestedPackId.toLowerCase())
    : undefined;
  if (requested) return requested;

  const value = hashSeed(
    `${ATTENTION_STUDY.studyVersion}:${sessionId}:pack`,
  )();
  return ATTENTION_STUDY.packs[value % ATTENTION_STUDY.packs.length];
}

function chooseMobileVariant(
  sessionId: string,
  requestedVariant?: string | null,
): MobileVariant {
  const normalized = requestedVariant?.toLowerCase();
  if (normalized === 'a' || normalized === 'b') return normalized;
  const value = hashSeed(
    `${ATTENTION_STUDY.studyVersion}:${sessionId}:mobile-variant`,
  )();
  return value % 2 === 0 ? 'a' : 'b';
}

export function createStudySession(
  profile: ParticipantProfile,
  device: StudyDevice,
  requestedPackId?: string | null,
  requestedMobileVariant?: string | null,
): StudySession {
  const participantId = crypto.randomUUID();
  const sessionId = crypto.randomUUID();
  const startedAt = new Date().toISOString();
  const protocolMode = detectStudyProtocol(
    device.viewportWidth,
    device.viewportHeight,
  );
  if (!protocolMode) {
    throw new Error('The current viewport cannot run a study protocol.');
  }
  const mobileVariant =
    protocolMode === 'mobile10'
      ? chooseMobileVariant(sessionId, requestedMobileVariant)
      : null;
  const choiceSetSize =
    ATTENTION_STUDY.protocols[protocolMode].choiceSetSize;
  const pack = choosePack(sessionId, requestedPackId);
  const trialOrder = seededShuffle(
    pack.gridIds,
    `${ATTENTION_STUDY.studyVersion}:${sessionId}:trials`,
  );
  const stimulusOrders = Object.fromEntries(
    pack.gridIds.map((gridId) => {
      const grid = GRID_BY_ID.get(gridId);
      if (!grid) throw new Error(`Unknown study grid: ${gridId}`);
      const stimulusIds = getGridStimulusIds(
        grid,
        protocolMode,
        mobileVariant,
      );
      return [
        gridId,
        seededShuffle(
          stimulusIds,
          `${ATTENTION_STUDY.studyVersion}:${sessionId}:${gridId}`,
        ),
      ];
    }),
  );

  const startEvent: StudyEvent = {
    schemaVersion: STUDY_SCHEMA_VERSION,
    studyVersion: ATTENTION_STUDY.studyVersion,
    participantId,
    sessionId,
    eventId: `${sessionId}.start`,
    eventType: 'session_started',
    occurredAt: startedAt,
    payload: {
      consented: true,
      consentedAt: startedAt,
      packId: pack.id,
      protocolMode,
      mobileVariant,
      choiceSetSize,
      profile,
      device,
    },
  };

  return {
    schemaVersion: STUDY_SCHEMA_VERSION,
    studyVersion: ATTENTION_STUDY.studyVersion,
    participantId,
    sessionId,
    packId: pack.id,
    protocolMode,
    mobileVariant,
    choiceSetSize,
    startedAt,
    profile,
    device,
    trialOrder,
    stimulusOrders,
    responses: [],
    events: [{ event: startEvent, syncStatus: 'pending' }],
  };
}

export function createTrialEvent(
  session: StudySession,
  response: TrialResponse,
): StudyEvent {
  return {
    schemaVersion: STUDY_SCHEMA_VERSION,
    studyVersion: ATTENTION_STUDY.studyVersion,
    participantId: session.participantId,
    sessionId: session.sessionId,
    eventId: `${session.sessionId}.trial-${String(response.trialIndex + 1).padStart(2, '0')}`,
    eventType: 'trial_completed',
    occurredAt: response.occurredAt,
    payload: {
      trialIndex: response.trialIndex,
      packId: response.packId,
      protocolMode: response.protocolMode,
      mobileVariant: response.mobileVariant,
      choiceSetSize: response.choiceSetSize,
      gridId: response.gridId,
      selectedStimulusId: response.selectedStimulusId,
      selectedPosition: response.selectedPosition,
      stimulusOrder: response.stimulusOrder,
      responseTimeMs: response.responseTimeMs,
      inputType: response.inputType,
      preloadWaitMs: response.preloadWaitMs,
    },
  };
}

export function createCompletionEvent(
  session: StudySession,
  completedAt: string,
): StudyEvent {
  return {
    schemaVersion: STUDY_SCHEMA_VERSION,
    studyVersion: ATTENTION_STUDY.studyVersion,
    participantId: session.participantId,
    sessionId: session.sessionId,
    eventId: `${session.sessionId}.complete`,
    eventType: 'session_completed',
    occurredAt: completedAt,
    payload: {
      packId: session.packId,
      protocolMode: session.protocolMode,
      mobileVariant: session.mobileVariant,
      choiceSetSize: session.choiceSetSize,
      completedTrials: session.responses.length,
      durationMs: Math.max(
        0,
        new Date(completedAt).getTime() - new Date(session.startedAt).getTime(),
      ),
      completedAt,
    },
  };
}

export function isStudySession(value: unknown): value is StudySession {
  if (!value || typeof value !== 'object') return false;
  const session = value as Partial<StudySession>;
  if (
    session.schemaVersion !== STUDY_SCHEMA_VERSION ||
    session.studyVersion !== ATTENTION_STUDY.studyVersion ||
    typeof session.participantId !== 'string' ||
    typeof session.sessionId !== 'string' ||
    typeof session.packId !== 'string' ||
    !['desktop20', 'mobile10'].includes(String(session.protocolMode)) ||
    !Number.isInteger(session.choiceSetSize) ||
    typeof session.startedAt !== 'string' ||
    !Array.isArray(session.trialOrder) ||
    !Array.isArray(session.responses) ||
    !Array.isArray(session.events) ||
    !session.stimulusOrders ||
    typeof session.stimulusOrders !== 'object'
  ) {
    return false;
  }

  const pack = PACK_BY_ID.get(session.packId);
  if (!pack) return false;
  const protocolMode = session.protocolMode as StudyProtocolMode;
  const expectedChoiceSetSize =
    ATTENTION_STUDY.protocols[protocolMode]?.choiceSetSize;
  const candidateMobileVariant = session.mobileVariant;
  if (
    session.choiceSetSize !== expectedChoiceSetSize ||
    (protocolMode === 'desktop20' && candidateMobileVariant !== null) ||
    (protocolMode === 'mobile10' &&
      candidateMobileVariant !== 'a' &&
      candidateMobileVariant !== 'b')
  ) {
    return false;
  }
  const mobileVariant = candidateMobileVariant as MobileVariant | null;

  const trialOrder = session.trialOrder;
  const stimulusOrders = session.stimulusOrders;
  const responses = session.responses;
  const events = session.events;
  const expectedPackGrids = new Set(pack.gridIds);

  if (
    trialOrder.length !== ATTENTION_STUDY.trialsPerParticipant ||
    new Set(trialOrder).size !== ATTENTION_STUDY.trialsPerParticipant ||
    !trialOrder.every((gridId) => expectedPackGrids.has(gridId)) ||
    responses.length > ATTENTION_STUDY.trialsPerParticipant ||
    (session.completedAt &&
      responses.length !== ATTENTION_STUDY.trialsPerParticipant)
  ) {
    return false;
  }

  for (const gridId of trialOrder) {
    const order = stimulusOrders[gridId];
    const grid = GRID_BY_ID.get(gridId);
    const expected = grid
      ? getGridStimulusIds(grid, protocolMode, mobileVariant)
      : null;
    if (
      !Array.isArray(order) ||
      order.length !== expectedChoiceSetSize ||
      new Set(order).size !== expectedChoiceSetSize ||
      !expected ||
      order.some((stimulusId) => !expected.includes(stimulusId))
    ) {
      return false;
    }
  }

  const responsesAreValid = responses.every((response, index) => {
    if (!response || typeof response !== 'object') return false;
    const order = stimulusOrders[response.gridId];
    return (
      response.trialIndex === index &&
      response.packId === session.packId &&
      response.protocolMode === protocolMode &&
      response.mobileVariant === mobileVariant &&
      response.choiceSetSize === expectedChoiceSetSize &&
      response.gridId === trialOrder[index] &&
      Array.isArray(response.stimulusOrder) &&
      response.stimulusOrder.length === expectedChoiceSetSize &&
      response.stimulusOrder.every(
        (stimulusId, position) => order?.[position] === stimulusId,
      ) &&
      Number.isInteger(response.selectedPosition) &&
      response.selectedPosition >= 0 &&
      response.selectedPosition < expectedChoiceSetSize &&
      order?.[response.selectedPosition] === response.selectedStimulusId
    );
  });
  if (!responsesAreValid) return false;

  if (
    !events.every(
      (storedEvent) =>
        storedEvent &&
        typeof storedEvent === 'object' &&
        storedEvent.event &&
        typeof storedEvent.event === 'object' &&
        storedEvent.event.sessionId === session.sessionId,
    )
  ) {
    return false;
  }

  return (
    events.some(
      (storedEvent) => storedEvent.event.eventType === 'session_started',
    ) &&
    (!session.completedAt ||
      events.some(
        (storedEvent) => storedEvent.event.eventType === 'session_completed',
      ))
  );
}

export function collectDevice(): StudyDevice {
  return {
    viewportWidth: Math.round(window.innerWidth),
    viewportHeight: Math.round(window.innerHeight),
    screenWidth: Math.round(window.screen.width),
    screenHeight: Math.round(window.screen.height),
    devicePixelRatio: Math.round(window.devicePixelRatio * 100) / 100,
    touchCapable: navigator.maxTouchPoints > 0,
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'unknown',
  };
}
