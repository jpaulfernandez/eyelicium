import { get, list } from '@vercel/blob';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import process from 'node:process';

import {
  applyBlobEnvironment,
  resolveBlobAuth,
} from '../src/lib/blob-auth.mjs';

function readArgument(name, fallback) {
  const index = process.argv.indexOf(name);
  return index === -1 ? fallback : process.argv[index + 1];
}

function csvCell(value) {
  if (value === null || value === undefined) return '';
  const text = typeof value === 'string' ? value : JSON.stringify(value);
  return `"${text.replaceAll('"', '""')}"`;
}

async function listAll(prefix, authOptions) {
  const blobs = [];
  let cursor;
  do {
    const page = await list({
      prefix,
      cursor,
      limit: 1000,
      ...authOptions,
    });
    blobs.push(...page.blobs);
    cursor = page.hasMore ? page.cursor : undefined;
  } while (cursor);
  return blobs;
}

async function readBlob(pathname, authOptions) {
  const result = await get(pathname, {
    access: 'private',
    useCache: false,
    ...authOptions,
  });
  if (!result?.stream) {
    throw new Error(`Could not read ${pathname}`);
  }
  return JSON.parse(await new Response(result.stream).text());
}

async function mapInBatches(values, batchSize, mapper) {
  const output = [];
  for (let index = 0; index < values.length; index += batchSize) {
    const batch = values.slice(index, index + batchSize);
    output.push(...(await Promise.all(batch.map(mapper))));
  }
  return output;
}

async function loadLocalBlobEnvironment() {
  try {
    const text = await readFile(path.resolve('.env.local'), 'utf8');
    applyBlobEnvironment(text);
  } catch {
    // A linked Vercel project or explicitly exported environment can provide
    // credentials without an .env.local file.
  }
}

await loadLocalBlobEnvironment();
const blobAuth = resolveBlobAuth();
if (!blobAuth) {
  throw new Error(
    'Blob credentials are required. Run `vercel link` and `vercel env pull .env.local`, or configure the legacy BLOB_READ_WRITE_TOKEN fallback.',
  );
}

const activeManifest = JSON.parse(
  await readFile(path.resolve('src/data/study-manifest.json'), 'utf8'),
);
const studyVersion = readArgument(
  '--study-version',
  activeManifest.studyVersion,
);
const stimulusCategoryById =
  studyVersion === activeManifest.studyVersion
    ? new Map(
        activeManifest.stimuli.map((stimulus) => [
          stimulus.id,
          stimulus.category,
        ]),
      )
    : new Map();
const timestamp = new Date().toISOString().replaceAll(':', '-');
const outputDirectory = path.resolve(
  readArgument(
    '--output',
    path.join(
      '..',
      'artifacts',
      'study',
      'exports',
      `${studyVersion}-${timestamp}`,
    ),
  ),
);
const prefix = `first-look-study/${studyVersion}/`;

const blobs = await listAll(prefix, blobAuth.options);
const downloaded = await mapInBatches(blobs, 20, async (blob) => {
  try {
    return {
      ok: true,
      pathname: blob.pathname,
      value: await readBlob(blob.pathname, blobAuth.options),
    };
  } catch (error) {
    return {
      ok: false,
      pathname: blob.pathname,
      error: error instanceof Error ? error.message : 'Unknown read error',
    };
  }
});

const valid = downloaded
  .filter((item) => item.ok && item.value?.event?.eventId)
  .map((item) => item.value);
const malformed = downloaded.filter(
  (item) => !item.ok || !item.value?.event?.eventId,
);
const deduplicated = new Map();
for (const item of valid) {
  deduplicated.set(item.event.eventId, item);
}
const events = [...deduplicated.values()].sort((left, right) => {
  const sessionOrder = left.event.sessionId.localeCompare(
    right.event.sessionId,
  );
  if (sessionOrder !== 0) return sessionOrder;
  return left.event.occurredAt.localeCompare(right.event.occurredAt);
});

const startBySession = new Map(
  events
    .filter((item) => item.event.eventType === 'session_started')
    .map((item) => [item.event.sessionId, item.event]),
);
const completedSessions = new Set(
  events
    .filter((item) => item.event.eventType === 'session_completed')
    .map((item) => item.event.sessionId),
);
const trialEvents = events.filter(
  (item) => item.event.eventType === 'trial_completed',
);

const csvColumns = [
  'participant_id',
  'session_id',
  'session_completed',
  'pack_id',
  'protocol_mode',
  'mobile_variant',
  'choice_set_size',
  'trial_index',
  'grid_id',
  'selected_stimulus_id',
  'selected_stimulus_category',
  'selected_position',
  'response_time_ms',
  'input_type',
  'preload_wait_ms',
  'occurred_at',
  'received_at',
  'usage_frequency',
  'content_familiarity',
  'viewport_width',
  'viewport_height',
  'timezone',
  'stimulus_order_json',
  'stimulus_category_order_json',
];
const csvRows = trialEvents.map((item) => {
  const { event, receivedAt } = item;
  const start = startBySession.get(event.sessionId);
  const profile = start?.payload?.profile ?? {};
  const device = start?.payload?.device ?? {};
  const values = [
    event.participantId,
    event.sessionId,
    completedSessions.has(event.sessionId),
    event.payload.packId,
    event.payload.protocolMode,
    event.payload.mobileVariant,
    event.payload.choiceSetSize,
    event.payload.trialIndex,
    event.payload.gridId,
    event.payload.selectedStimulusId,
    stimulusCategoryById.get(event.payload.selectedStimulusId),
    event.payload.selectedPosition,
    event.payload.responseTimeMs,
    event.payload.inputType,
    event.payload.preloadWaitMs,
    event.occurredAt,
    receivedAt,
    profile.usageFrequency,
    profile.contentFamiliarity ?? profile.categoryFamiliarity,
    device.viewportWidth,
    device.viewportHeight,
    device.timezone,
    event.payload.stimulusOrder,
    Array.isArray(event.payload.stimulusOrder)
      ? event.payload.stimulusOrder.map((id) => stimulusCategoryById.get(id))
      : [],
  ];
  return values.map(csvCell).join(',');
});

const sessionIds = new Set(events.map((item) => item.event.sessionId));
const packCounts = {};
const protocolCounts = {};
const mobileVariantCounts = {};
for (const event of startBySession.values()) {
  const packId = event.payload?.packId ?? 'unknown';
  const protocolMode = event.payload?.protocolMode ?? 'unknown';
  packCounts[packId] = (packCounts[packId] ?? 0) + 1;
  protocolCounts[protocolMode] = (protocolCounts[protocolMode] ?? 0) + 1;
  if (protocolMode === 'mobile10') {
    const mobileVariant = event.payload?.mobileVariant ?? 'unknown';
    mobileVariantCounts[mobileVariant] =
      (mobileVariantCounts[mobileVariant] ?? 0) + 1;
  }
}
const summary = {
  exportedAt: new Date().toISOString(),
  studyVersion,
  studyCategory:
    studyVersion === activeManifest.studyVersion
      ? activeManifest.category
      : 'historical',
  blobPrefix: prefix,
  blobObjects: blobs.length,
  uniqueEvents: events.length,
  sessions: sessionIds.size,
  completedSessions: completedSessions.size,
  incompleteSessions: sessionIds.size - completedSessions.size,
  trialEvents: trialEvents.length,
  sessionsByPack: packCounts,
  sessionsByProtocol: protocolCounts,
  mobileSessionsByVariant: mobileVariantCounts,
  malformedObjects: malformed.map((item) => ({
    pathname: item.pathname,
    error: item.error ?? 'Event envelope missing',
  })),
};

await mkdir(outputDirectory, { recursive: true });
await Promise.all([
  writeFile(
    path.join(outputDirectory, 'events.ndjson'),
    events.length > 0
      ? `${events.map((item) => JSON.stringify(item)).join('\n')}\n`
      : '',
    'utf8',
  ),
  writeFile(
    path.join(outputDirectory, 'trials.csv'),
    `${csvColumns.join(',')}\n${csvRows.join('\n')}${csvRows.length ? '\n' : ''}`,
    'utf8',
  ),
  writeFile(
    path.join(outputDirectory, 'summary.json'),
    `${JSON.stringify(summary, null, 2)}\n`,
    'utf8',
  ),
]);

console.log(`Exported ${events.length} events from ${sessionIds.size} sessions.`);
console.log(`Completed sessions: ${completedSessions.size}`);
console.log(`Blob authentication: ${blobAuth.mode}`);
console.log(`Output: ${outputDirectory}`);
