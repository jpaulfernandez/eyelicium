import { put } from '@vercel/blob';
import { NextResponse } from 'next/server';

import { resolveBlobAuth } from '@/lib/blob-auth.mjs';
import {
  ATTENTION_STUDY,
  GRID_BY_ID,
  PACK_BY_ID,
  STUDY_SCHEMA_VERSION,
  detectStudyProtocol,
  getGridStimulusIds,
  type MobileVariant,
  type StudyEvent,
  type StudyProtocolMode,
} from '@/lib/study';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

const MAX_BODY_BYTES = 64 * 1024;
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const EVENT_ID_PATTERN =
  /^[0-9a-f-]{36}\.(?:start|complete|trial-\d{2})$/i;

function json(
  body: Record<string, unknown>,
  status: number,
): NextResponse<Record<string, unknown>> {
  return NextResponse.json(body, {
    status,
    headers: {
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
    },
  });
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === 'object' && !Array.isArray(value);
}

function isBoundedNumber(
  value: unknown,
  minimum: number,
  maximum: number,
): value is number {
  return (
    typeof value === 'number' &&
    Number.isFinite(value) &&
    value >= minimum &&
    value <= maximum
  );
}

function isBoundedInteger(
  value: unknown,
  minimum: number,
  maximum: number,
): value is number {
  return Number.isInteger(value) && isBoundedNumber(value, minimum, maximum);
}

function isIsoDate(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    value.length <= 40 &&
    Number.isFinite(Date.parse(value))
  );
}

function getPackId(payload: Record<string, unknown>): string | null {
  return typeof payload.packId === 'string' && PACK_BY_ID.has(payload.packId)
    ? payload.packId
    : null;
}

type ProtocolContext = {
  protocolMode: StudyProtocolMode;
  mobileVariant: MobileVariant | null;
  choiceSetSize: number;
};

function getProtocolContext(
  payload: Record<string, unknown>,
): ProtocolContext | null {
  const protocolMode = payload.protocolMode;
  if (protocolMode !== 'desktop20' && protocolMode !== 'mobile10') return null;

  const definition = ATTENTION_STUDY.protocols[protocolMode];
  if (payload.choiceSetSize !== definition.choiceSetSize) return null;

  if (protocolMode === 'desktop20') {
    return payload.mobileVariant === null
      ? {
          protocolMode,
          mobileVariant: null,
          choiceSetSize: definition.choiceSetSize,
        }
      : null;
  }

  return payload.mobileVariant === 'a' || payload.mobileVariant === 'b'
    ? {
        protocolMode,
        mobileVariant: payload.mobileVariant,
        choiceSetSize: definition.choiceSetSize,
      }
    : null;
}

function validateStartPayload(payload: Record<string, unknown>): string | null {
  if (payload.consented !== true || !isIsoDate(payload.consentedAt)) {
    return 'Consent is required.';
  }
  if (!getPackId(payload)) {
    return 'Study pack is invalid.';
  }
  const protocol = getProtocolContext(payload);
  if (!protocol) {
    return 'Study protocol is invalid.';
  }
  if (!isRecord(payload.profile) || !isRecord(payload.device)) {
    return 'Participant profile or device context is missing.';
  }

  const usageValues = new Set([
    'daily',
    'several_times_a_week',
    'about_weekly',
    'less_than_weekly',
  ]);
  const familiarityValues = new Set([
    'not_familiar',
    'somewhat_familiar',
    'very_familiar',
  ]);
  if (
    !usageValues.has(String(payload.profile.usageFrequency)) ||
    !familiarityValues.has(String(payload.profile.contentFamiliarity))
  ) {
    return 'Participant profile is invalid.';
  }

  const device = payload.device;
  if (
    !isBoundedInteger(device.viewportWidth, 320, 10000) ||
    !isBoundedInteger(device.viewportHeight, 320, 10000) ||
    !isBoundedInteger(device.screenWidth, 320, 10000) ||
    !isBoundedInteger(device.screenHeight, 320, 10000) ||
    !isBoundedNumber(device.devicePixelRatio, 0.5, 8) ||
    typeof device.touchCapable !== 'boolean' ||
    typeof device.timezone !== 'string' ||
    device.timezone.length > 80
  ) {
    return 'Device context is invalid.';
  }
  if (
    detectStudyProtocol(device.viewportWidth, device.viewportHeight) !==
    protocol.protocolMode
  ) {
    return 'Device viewport does not match the study protocol.';
  }
  return null;
}

function validateTrialPayload(
  event: StudyEvent,
  payload: Record<string, unknown>,
): string | null {
  const packId = getPackId(payload);
  const protocol = getProtocolContext(payload);
  if (
    !packId ||
    !protocol ||
    !isBoundedInteger(
      payload.trialIndex,
      0,
      ATTENTION_STUDY.trialsPerParticipant - 1,
    ) ||
    typeof payload.gridId !== 'string' ||
    typeof payload.selectedStimulusId !== 'string' ||
    !isBoundedInteger(
      payload.selectedPosition,
      0,
      (protocol?.choiceSetSize ?? 0) - 1,
    ) ||
    !Array.isArray(payload.stimulusOrder) ||
    !isBoundedNumber(payload.responseTimeMs, 0, 300000) ||
    !isBoundedNumber(payload.preloadWaitMs, 0, 300000) ||
    !['pointer', 'keyboard'].includes(String(payload.inputType))
  ) {
    return 'Trial response is invalid.';
  }

  const expectedEventId = `${event.sessionId}.trial-${String(
    payload.trialIndex + 1,
  ).padStart(2, '0')}`;
  if (event.eventId !== expectedEventId) {
    return 'Trial event ID does not match its index.';
  }

  const pack = PACK_BY_ID.get(packId);
  const grid = GRID_BY_ID.get(payload.gridId);
  const expectedIds = grid
    ? getGridStimulusIds(
        grid,
        protocol.protocolMode,
        protocol.mobileVariant,
      )
    : null;
  if (
    !pack?.gridIds.includes(payload.gridId) ||
    !grid ||
    !expectedIds ||
    payload.stimulusOrder.length !== protocol.choiceSetSize
  ) {
    return 'Trial grid is not assigned to this pack.';
  }
  if (
    payload.stimulusOrder.some((value) => typeof value !== 'string') ||
    new Set(payload.stimulusOrder).size !== protocol.choiceSetSize
  ) {
    return 'Trial order must contain unique stimulus IDs.';
  }

  const actualIds = [...payload.stimulusOrder].sort();
  const sortedExpectedIds = [...expectedIds].sort();
  if (actualIds.some((value, index) => value !== sortedExpectedIds[index])) {
    return 'Trial order does not match the assigned grid.';
  }
  if (
    payload.stimulusOrder[payload.selectedPosition] !==
    payload.selectedStimulusId
  ) {
    return 'Selected position does not match the selected stimulus.';
  }
  return null;
}

function validateEvent(value: unknown): string | null {
  if (!isRecord(value)) return 'Request body must be a JSON object.';

  const event = value as StudyEvent;
  if (
    event.schemaVersion !== STUDY_SCHEMA_VERSION ||
    event.studyVersion !== ATTENTION_STUDY.studyVersion ||
    !UUID_PATTERN.test(String(event.participantId)) ||
    !UUID_PATTERN.test(String(event.sessionId)) ||
    !EVENT_ID_PATTERN.test(String(event.eventId)) ||
    !isIsoDate(event.occurredAt) ||
    !isRecord(event.payload)
  ) {
    return 'Event envelope is invalid.';
  }

  if (event.eventType === 'session_started') {
    if (event.eventId !== `${event.sessionId}.start`) {
      return 'Start event ID is invalid.';
    }
    return validateStartPayload(event.payload);
  }
  if (event.eventType === 'trial_completed') {
    return validateTrialPayload(event, event.payload);
  }
  if (event.eventType === 'session_completed') {
    if (
      event.eventId !== `${event.sessionId}.complete` ||
      !getPackId(event.payload) ||
      !getProtocolContext(event.payload) ||
      event.payload.completedTrials !== ATTENTION_STUDY.trialsPerParticipant ||
      !isBoundedNumber(event.payload.durationMs, 0, 24 * 60 * 60 * 1000) ||
      !isIsoDate(event.payload.completedAt)
    ) {
      return 'Completion payload is invalid.';
    }
    return null;
  }
  return 'Event type is invalid.';
}

export async function POST(request: Request) {
  const origin = request.headers.get('origin');
  if (origin) {
    try {
      const originHost = new URL(origin).host;
      const expectedHosts = new Set(
        [
          request.headers.get('host'),
          request.headers.get('x-forwarded-host'),
          new URL(request.url).host,
        ].filter((value): value is string => Boolean(value)),
      );
      if (!expectedHosts.has(originHost)) {
        return json({ stored: false, error: 'cross-origin-request' }, 403);
      }
    } catch {
      return json({ stored: false, error: 'invalid-origin' }, 403);
    }
  }

  const declaredLength = Number(request.headers.get('content-length') || 0);
  if (declaredLength > MAX_BODY_BYTES) {
    return json({ stored: false, error: 'payload-too-large' }, 413);
  }

  const rawBody = await request.text();
  if (new TextEncoder().encode(rawBody).byteLength > MAX_BODY_BYTES) {
    return json({ stored: false, error: 'payload-too-large' }, 413);
  }

  let value: unknown;
  try {
    value = JSON.parse(rawBody);
  } catch {
    return json({ stored: false, error: 'invalid-json' }, 400);
  }

  const validationError = validateEvent(value);
  if (validationError) {
    return json(
      { stored: false, error: 'invalid-event', detail: validationError },
      400,
    );
  }

  const event = value as StudyEvent;
  const blobAuth = resolveBlobAuth();
  if (!blobAuth) {
    return json({ stored: false, backend: 'browser-only' }, 202);
  }

  const pathname = [
    'first-look-study',
    event.studyVersion,
    event.sessionId,
    `${event.eventId}.json`,
  ].join('/');

  try {
    await put(
      pathname,
      JSON.stringify({
        receivedAt: new Date().toISOString(),
        event,
      }),
      {
        access: 'private',
        addRandomSuffix: false,
        allowOverwrite: true,
        contentType: 'application/json',
        cacheControlMaxAge: 60,
        ...blobAuth.options,
      },
    );
    return json({ stored: true, backend: 'vercel-blob' }, 201);
  } catch (error) {
    console.error(
      `Eyelicium choice-study event storage failed (${blobAuth.mode}):`,
      error instanceof Error ? error.message : 'unknown error',
    );
    return json(
      { stored: false, backend: 'vercel-blob', error: 'storage-unavailable' },
      503,
    );
  }
}
