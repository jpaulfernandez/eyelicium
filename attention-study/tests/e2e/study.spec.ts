import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';
import { randomUUID } from 'node:crypto';

import manifest from '../../src/data/study-manifest.json';

const STORAGE_KEY = 'first-look:first-look-general-v1';

test('the general manifest balances categories across every protocol', () => {
  expect(manifest.schemaVersion).toBe(4);
  expect(manifest.category).toBe('general');
  expect(manifest.populationLabel).toBe('YouTube thumbnails');
  expect(manifest.contentLabel).toBe('different types of YouTube content');
  expect(manifest.categories).toHaveLength(10);
  expect(manifest.stimuli).toHaveLength(500);
  expect(manifest.grids).toHaveLength(25);
  expect(manifest.packs).toHaveLength(5);
  expect(manifest.trialsPerParticipant).toBe(10);
  expect(manifest.protocols.desktop20.choiceSetSize).toBe(20);
  expect(manifest.protocols.desktop20.recommendedParticipants).toBe(50);
  expect(manifest.protocols.mobile10.choiceSetSize).toBe(10);
  expect(manifest.protocols.mobile10.recommendedParticipants).toBe(100);

  const assignedStimuli = manifest.grids.flatMap((grid) => grid.stimulusIds);
  expect(assignedStimuli).toHaveLength(500);
  expect(new Set(assignedStimuli).size).toBe(500);
  const categoryByStimulus = new Map(
    manifest.stimuli.map((stimulus) => [stimulus.id, stimulus.category]),
  );
  const expectedCategories = new Set(
    manifest.categories.map((category) => category.id),
  );
  const categoryExposure = new Map<string, number>();
  for (const stimulus of manifest.stimuli) {
    categoryExposure.set(
      stimulus.category,
      (categoryExposure.get(stimulus.category) ?? 0) + 1,
    );
  }
  expect(new Set(categoryExposure.keys())).toEqual(expectedCategories);
  expect([...categoryExposure.values()].sort()).toEqual(Array(10).fill(50));

  for (const grid of manifest.grids) {
    expect(grid.stimulusIds).toHaveLength(manifest.gridSize);
    expect(new Set(grid.stimulusIds).size).toBe(manifest.gridSize);
    expect(grid.mobileVariants.a).toHaveLength(10);
    expect(grid.mobileVariants.b).toHaveLength(10);
    expect(
      new Set([...grid.mobileVariants.a, ...grid.mobileVariants.b]),
    ).toEqual(new Set(grid.stimulusIds));
    for (const variant of [
      grid.mobileVariants.a,
      grid.mobileVariants.b,
    ]) {
      expect(
        new Set(variant.map((stimulusId) => categoryByStimulus.get(stimulusId))),
      ).toEqual(expectedCategories);
    }
  }

  const gridExposure = new Map<string, number>();
  for (const pack of manifest.packs) {
    expect(pack.gridIds).toHaveLength(manifest.trialsPerParticipant);
    expect(new Set(pack.gridIds).size).toBe(
      manifest.trialsPerParticipant,
    );
    for (const gridId of pack.gridIds) {
      gridExposure.set(gridId, (gridExposure.get(gridId) ?? 0) + 1);
    }
  }
  expect([...gridExposure.values()]).toEqual(
    Array(manifest.gridCount).fill(2),
  );
});

test('onboarding is concise, accessible, and blocks an undersized viewport', async ({
  page,
}) => {
  await page.setViewportSize({ width: 320, height: 568 });
  await page.goto('/');

  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'What catches your eye?',
    }),
  ).toBeVisible();
  await expect(page.getByText('Two quick questions')).toBeVisible();
  await expect(page.locator('select')).toHaveCount(2);
  await expect(page.locator('.study-instructions')).toHaveCount(0);
  await expect(page.locator('.study-inline-warning')).toContainText(
    'Use a portrait phone',
  );
  await expect(
    page.getByRole('button', { name: 'Start study' }),
  ).toBeDisabled();

  const horizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(horizontalOverflow).toBe(false);

  const results = await new AxeBuilder({ page }).analyze();
  const serious = results.violations.filter(
    (violation) =>
      violation.impact === 'serious' || violation.impact === 'critical',
  );
  expect(serious, JSON.stringify(serious, null, 2)).toEqual([]);
});

test('?reset clears the saved session and preserves recruitment parameters', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.evaluate((storageKey) => {
    window.localStorage.setItem(storageKey, '{"existing":true}');
  }, STORAGE_KEY);

  await page.goto('/?pack=p02&variant=a&reset');
  await expect(page).toHaveURL(/\?pack=p02&variant=a$/);
  await expect(
    page.getByRole('heading', { level: 1, name: 'What catches your eye?' }),
  ).toBeVisible();
  await expect
    .poll(() =>
      page.evaluate((storageKey) => {
        return window.localStorage.getItem(storageKey);
      }, STORAGE_KEY),
    )
    .toBeNull();
});

test('mobile shows 10 readable choices and syncs an incomplete session immediately', async ({
  page,
}) => {
  const uploadedEvents: Array<{
    eventType: string;
    payload: Record<string, unknown>;
  }> = [];
  await page.route('**/api/events', async (route) => {
    uploadedEvents.push(route.request().postDataJSON());
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify({ stored: true, backend: 'vercel-blob' }),
    });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/?pack=p02&variant=a');
  await page.getByLabel('How often do you watch YouTube?').selectOption('daily');
  await page
    .getByLabel(
      'How familiar are you with different types of YouTube content?',
    )
    .selectOption('very_familiar');
  await page.getByLabel(/I am 18 or older/).check();
  await page.getByRole('button', { name: 'Start study' }).click();

  const assignedSession = await page.evaluate((storageKey) => {
    const value = window.localStorage.getItem(storageKey);
    return value ? JSON.parse(value) : null;
  }, STORAGE_KEY);
  expect(assignedSession).toMatchObject({
    packId: 'p02',
    protocolMode: 'mobile10',
    mobileVariant: 'a',
    choiceSetSize: 10,
  });
  for (const gridId of assignedSession.trialOrder) {
    const grid = manifest.grids.find((item) => item.id === gridId)!;
    expect(new Set(assignedSession.stimulusOrders[gridId])).toEqual(
      new Set(grid.mobileVariants.a),
    );
  }

  await page.setViewportSize({ width: 390, height: 640 });
  const revealButton = page.getByRole('button', { name: 'Tap to reveal' });
  await expect(revealButton).toBeEnabled({ timeout: 10_000 });
  await revealButton.click();

  const choices = page.locator('.study-thumbnail-choice');
  await expect(choices).toHaveCount(
    manifest.protocols.mobile10.choiceSetSize,
  );
  await expect(choices.first()).toBeVisible();
  const boxes = await choices.evaluateAll((elements) =>
    elements.map((element) => {
      const box = element.getBoundingClientRect();
      return {
        left: box.left,
        top: box.top,
        right: box.right,
        bottom: box.bottom,
      };
    }),
  );
  expect(
    boxes.every(
      (box) =>
        box.left >= 0 &&
        box.top >= 0 &&
        box.right <= 390 &&
        box.bottom <= 640,
    ),
  ).toBe(true);
  await choices.first().click();

  await expect
    .poll(() => uploadedEvents.length, { timeout: 10_000 })
    .toBe(2);
  expect(uploadedEvents.map((event) => event.eventType)).toEqual([
    'session_started',
    'trial_completed',
  ]);
  expect(uploadedEvents[0].payload.profile).toEqual({
    usageFrequency: 'daily',
    contentFamiliarity: 'very_familiar',
  });
  expect(uploadedEvents[1].payload).toMatchObject({
    packId: 'p02',
    protocolMode: 'mobile10',
    mobileVariant: 'a',
    choiceSetSize: 10,
  });

  const partialSession = await page.evaluate((storageKey) => {
    const value = window.localStorage.getItem(storageKey);
    return value ? JSON.parse(value) : null;
  }, STORAGE_KEY);
  expect(partialSession.responses).toHaveLength(1);
  expect(partialSession.completedAt).toBeUndefined();

  await page.reload();
  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'Continue where you left off.',
    }),
  ).toBeVisible();
  await expect(page.getByText(/saved 1 of 10 rounds/)).toBeVisible();
});

test('a participant receives the requested pack and can finish all 10 rounds', async ({
  page,
}) => {
  test.setTimeout(60_000);
  const uploadedEvents: Record<string, unknown>[] = [];
  await page.route('**/api/events', async (route) => {
    uploadedEvents.push(route.request().postDataJSON());
    await route.fulfill({
      status: 201,
      contentType: 'application/json',
      body: JSON.stringify({ stored: true, backend: 'vercel-blob' }),
    });
  });

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/?pack=p01');
  await page.getByLabel('How often do you watch YouTube?').selectOption('daily');
  await page
    .getByLabel(
      'How familiar are you with different types of YouTube content?',
    )
    .selectOption('somewhat_familiar');
  await page.getByLabel(/I am 18 or older/).check();
  await page.getByRole('button', { name: 'Start study' }).click();

  const assignedSession = await page.evaluate((storageKey) => {
    const value = window.localStorage.getItem(storageKey);
    return value ? JSON.parse(value) : null;
  }, STORAGE_KEY);
  expect(assignedSession.packId).toBe('p01');
  expect(assignedSession.protocolMode).toBe('desktop20');
  expect(assignedSession.mobileVariant).toBeNull();
  expect(assignedSession.choiceSetSize).toBe(
    manifest.protocols.desktop20.choiceSetSize,
  );
  expect(new Set(assignedSession.trialOrder)).toEqual(
    new Set(manifest.packs[0].gridIds),
  );

  for (
    let trialIndex = 0;
    trialIndex < manifest.trialsPerParticipant;
    trialIndex += 1
  ) {
    if (trialIndex === 1) {
      await page.reload();
      await expect(
        page.getByRole('heading', {
          level: 1,
          name: 'Continue where you left off.',
        }),
      ).toBeVisible();
      await page.getByRole('button', { name: 'Continue study' }).click();
    }

    if (trialIndex > 0 && trialIndex % 5 === 0) {
      await expect(page.getByText('Short pause')).toBeVisible();
      const continueButton = page.getByRole('button', { name: 'Continue' });
      await expect(continueButton).toBeEnabled({ timeout: 10_000 });
      await continueButton.click();
    }

    const revealButton = page.getByRole('button', {
      name: 'Press Space to reveal',
    });
    await expect(revealButton).toBeEnabled({ timeout: 10_000 });
    await page.keyboard.press('Space');

    const choices = page.locator('.study-thumbnail-choice');
    await expect(choices).toHaveCount(manifest.gridSize);
    await expect(choices.first()).toBeVisible();
    const sources = await choices.locator('img').evaluateAll((images) =>
      images.map((image) => image.getAttribute('src')),
    );
    expect(new Set(sources).size).toBe(manifest.gridSize);
    await choices.first().dispatchEvent('pointerdown', {
      button: 0,
      pointerType: 'mouse',
    });
  }

  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'Thank you for trusting your first reaction.',
    }),
  ).toBeVisible();
  await expect(page.getByText('Uploaded securely')).toBeVisible();

  await expect
    .poll(() => uploadedEvents.length, { timeout: 10_000 })
    .toBe(manifest.trialsPerParticipant + 2);
  const trialEvents = uploadedEvents.filter(
    (event) => event.eventType === 'trial_completed',
  ) as Array<{ payload: Record<string, unknown> }>;
  expect(trialEvents).toHaveLength(manifest.trialsPerParticipant);
  expect(trialEvents.every((event) => event.payload.packId === 'p01')).toBe(
    true,
  );
  expect(
    trialEvents.every(
      (event) =>
        event.payload.protocolMode === 'desktop20' &&
        event.payload.mobileVariant === null &&
        event.payload.choiceSetSize ===
          manifest.protocols.desktop20.choiceSetSize,
    ),
  ).toBe(true);
  expect(trialEvents[0].payload.stimulusOrder).toHaveLength(manifest.gridSize);
  expect(trialEvents[0].payload.selectedPosition).toBe(0);
  expect(Number(trialEvents[0].payload.responseTimeMs)).toBeGreaterThanOrEqual(
    0,
  );

  const persisted = await page.evaluate((storageKey) => {
    const value = window.localStorage.getItem(storageKey);
    return value ? JSON.parse(value) : null;
  }, STORAGE_KEY);
  expect(persisted.responses).toHaveLength(manifest.trialsPerParticipant);
  expect(persisted.completedAt).toBeTruthy();

  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download JSON backup' }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^first-look-.+\.json$/);
});

test('event API validates desktop and mobile protocols plus pack membership', async ({
  request,
}) => {
  const sessionId = randomUUID();
  const participantId = randomUUID();
  const occurredAt = new Date().toISOString();
  const startEvent = {
    schemaVersion: manifest.schemaVersion,
    studyVersion: manifest.studyVersion,
    participantId,
    sessionId,
    eventId: `${sessionId}.start`,
    eventType: 'session_started',
    occurredAt,
    payload: {
      consented: true,
      consentedAt: occurredAt,
      packId: 'p01',
      protocolMode: 'desktop20',
      mobileVariant: null,
      choiceSetSize: manifest.protocols.desktop20.choiceSetSize,
      profile: {
        usageFrequency: 'daily',
        contentFamiliarity: 'somewhat_familiar',
      },
      device: {
        viewportWidth: 1280,
        viewportHeight: 800,
        screenWidth: 1440,
        screenHeight: 900,
        devicePixelRatio: 2,
        touchCapable: false,
        timezone: 'Asia/Manila',
      },
    },
  };

  const fallbackResponse = await request.post('/api/events', {
    data: startEvent,
    headers: { Origin: 'http://127.0.0.1:3001' },
  });
  expect(fallbackResponse.status()).toBe(202);
  await expect(fallbackResponse.json()).resolves.toMatchObject({
    stored: false,
    backend: 'browser-only',
  });

  const mobileSessionId = randomUUID();
  const mobileParticipantId = randomUUID();
  const mobileStartEvent = {
    ...startEvent,
    participantId: mobileParticipantId,
    sessionId: mobileSessionId,
    eventId: `${mobileSessionId}.start`,
    payload: {
      ...startEvent.payload,
      protocolMode: 'mobile10',
      mobileVariant: 'a',
      choiceSetSize: manifest.protocols.mobile10.choiceSetSize,
      device: {
        ...startEvent.payload.device,
        viewportWidth: 390,
        viewportHeight: 844,
        screenWidth: 390,
        screenHeight: 844,
        devicePixelRatio: 3,
        touchCapable: true,
      },
    },
  };
  const mobileStartResponse = await request.post('/api/events', {
    data: mobileStartEvent,
  });
  expect(mobileStartResponse.status()).toBe(202);

  const mobileGrid = manifest.grids.find(
    (grid) => manifest.packs[0].gridIds.includes(grid.id),
  )!;
  const mobileTrialResponse = await request.post('/api/events', {
    data: {
      ...mobileStartEvent,
      eventId: `${mobileSessionId}.trial-01`,
      eventType: 'trial_completed',
      payload: {
        trialIndex: 0,
        packId: 'p01',
        protocolMode: 'mobile10',
        mobileVariant: 'a',
        choiceSetSize: manifest.protocols.mobile10.choiceSetSize,
        gridId: mobileGrid.id,
        selectedStimulusId: mobileGrid.mobileVariants.a[0],
        selectedPosition: 0,
        stimulusOrder: mobileGrid.mobileVariants.a,
        responseTimeMs: 420,
        inputType: 'pointer',
        preloadWaitMs: 80,
      },
    },
  });
  expect(mobileTrialResponse.status()).toBe(202);

  const outOfPackGrid = manifest.grids.find(
    (grid) => !manifest.packs[0].gridIds.includes(grid.id),
  )!;
  const invalidResponse = await request.post('/api/events', {
    data: {
      ...startEvent,
      eventId: `${sessionId}.trial-01`,
      eventType: 'trial_completed',
      payload: {
        trialIndex: 0,
        packId: 'p01',
        protocolMode: 'desktop20',
        mobileVariant: null,
        choiceSetSize: manifest.protocols.desktop20.choiceSetSize,
        gridId: outOfPackGrid.id,
        selectedStimulusId: outOfPackGrid.stimulusIds[0],
        selectedPosition: 0,
        stimulusOrder: outOfPackGrid.stimulusIds,
        responseTimeMs: 420,
        inputType: 'pointer',
        preloadWaitMs: 80,
      },
    },
  });
  expect(invalidResponse.status()).toBe(400);
  await expect(invalidResponse.json()).resolves.toMatchObject({
    stored: false,
    error: 'invalid-event',
  });
});
