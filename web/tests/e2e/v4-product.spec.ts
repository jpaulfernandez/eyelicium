import AxeBuilder from '@axe-core/playwright';
import { expect, Page, test } from '@playwright/test';
import {
  attentionCompareFixture,
  attentionScoreFixture,
  channelContextFixture,
  ONE_PIXEL_PNG,
  profileFixture,
  rankingFixture,
  v5AnalysisFixture,
} from './fixtures';

async function expectNoSeriousViolations(page: Page) {
  const results = await new AxeBuilder({ page }).analyze();
  const serious = results.violations.filter(
    (violation) => violation.impact === 'serious' || violation.impact === 'critical',
  );
  expect(serious, JSON.stringify(serious, null, 2)).toEqual([]);
}

async function mockJson(page: Page, payload: unknown) {
  await page.route('**/api/proxy?*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(payload),
    });
  });
}

async function mockCreatorReport(page: Page, analysis = v5AnalysisFixture()) {
  await page.route('**/api/proxy?*', async (route) => {
    const path = new URL(route.request().url()).searchParams.get('path');
    const payload =
      path === '/v1/attention/score'
        ? attentionScoreFixture()
        : path === '/v1/attention/compare'
          ? attentionCompareFixture()
        : path === '/v5/channel-context'
          ? channelContextFixture()
          : analysis;
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(payload),
    });
  });
}

async function uploadCandidates(page: Page, count: 2 | 3) {
  if (count === 3) {
    await page.getByRole('button', { name: 'Add third candidate' }).click();
  }
  const inputs = page.locator('.candidate-input input[type="file"]');
  await expect(inputs).toHaveCount(count);
  for (let index = 0; index < count; index += 1) {
    await inputs.nth(index).setInputFiles({
      name: `candidate-${index + 1}.png`,
      mimeType: 'image/png',
      buffer: ONE_PIXEL_PNG,
    });
  }
}

test('home opens directly into the thumbnail tool and stays mobile safe', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await page.goto('/');

  await expect(
    page.getByRole('link', { name: /Review one thumbnail/ }),
  ).toHaveAttribute('aria-current', 'page');
  await expect(
    page
      .getByRole('navigation', { name: 'Choose a thumbnail test' })
      .getByRole('link', { name: /Compare A\/B/ }),
  ).toHaveAttribute('href', '/ab-test');
  await expect(page.getByRole('heading', { level: 2, name: 'Add your thumbnail' })).toBeVisible();
  await expect(page.locator('.app-workbench-header')).toHaveCount(0);
  await expect(page.getByRole('navigation', { name: 'Main navigation' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Channel' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'Rank candidates' })).toHaveCount(0);

  await page.keyboard.press('Tab');
  await expect(page.locator(':focus')).toBeVisible();
  await expectNoSeriousViolations(page);
});

test('research journey explains the study visually on mobile', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await page.goto('/method');

  await expect(page).toHaveURL(/\/methodology$/);
  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'Thumbnails and our subconscious mind.',
    }),
  ).toBeVisible();
  await expect(page.getByText('42,488 images', { exact: true })).toBeVisible();
  await expect(page.getByText('The seven-check rubric', { exact: true })).toBeVisible();
  await expect(page.getByText('0.5486', { exact: true })).toBeVisible();
  await expect(page.getByText('53.5% exact', { exact: true })).toBeVisible();
  await expect(page.getByText('R² 0.003', { exact: true })).toBeVisible();
  await expect(page.getByText('This was not truly unsupervised training.')).toBeVisible();

  const horizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(horizontalOverflow).toBe(false);
  await expectNoSeriousViolations(page);
});

test('thumbnail test opens a visual, creator-facing report', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 900 });
  await mockCreatorReport(page);
  await page.route('**/api/thumbnail?*', async (route) => {
    await route.fulfill({
      status: 200,
      contentType: 'image/png',
      body: ONE_PIXEL_PNG,
    });
  });
  await page.goto('/');

  await expect(page.locator('.app-workbench-header')).toHaveCount(0);
  await expect(page.locator('.v5-step-number')).toHaveCount(0);
  await page.getByLabel('Video title').fill('One shared title');
  await page.getByLabel('Category').selectOption('education');
  await page.locator('input[type="file"]').setInputFiles({
    name: 'draft.png',
    mimeType: 'image/png',
    buffer: ONE_PIXEL_PNG,
  });
  await page.getByRole('button', { name: 'Show me the report' }).click();

  await expect(page).toHaveURL(/\/report$/);
  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'How it will look on YouTube',
    }),
  ).toBeVisible();
  await expect(page.getByText('Desktop home', { exact: true })).toBeVisible();
  await expect(page.getByText('Mobile home', { exact: true })).toBeVisible();
  await expect(page.getByText('Education test set', { exact: true })).toBeVisible();
  await expect(
    page.getByRole('heading', {
      level: 2,
      name: 'Hooray! Your thumbnail scored strongly in our attention test.',
    }),
  ).toBeVisible();
  await expect(page.getByText('Design and perception checks', { exact: true })).toBeVisible();
  await expect(page.getByText('Visual dictionary', { exact: true })).toBeVisible();
  await expect(page.getByText('Saliency', { exact: true })).toBeVisible();
  await expect(page.locator('.annotated-frame')).toBeVisible();
  await expect(page.getByText("What's good", { exact: true })).toBeVisible();
  await expect(page.getByText('What could be better', { exact: true })).toBeVisible();
  await expect(page.locator('.rubric-result-bars li')).toHaveCount(7);
  await expect(page.getByText('Category check', { exact: true })).toBeVisible();
  await expect(
    page.getByRole('heading', {
      level: 2,
      name: 'Your thumbnail looks at home in Education.',
    }),
  ).toBeVisible();
  await expect(page.locator('.v5-channel-strip.is-empty')).toBeVisible();
  await expect(
    page.getByRole('heading', {
      level: 2,
      name: 'Want to compare this thumbnail with your own channel?',
    }),
  ).toBeVisible();
  await expect(page.locator('.v5-verdict')).toHaveCount(0);
  await expect(page.locator('.v5-evidence-register')).toHaveCount(0);
  await expect(page.locator('.v5-gap-section')).toHaveCount(0);
  await expect(page.getByText(/Review v/i)).toHaveCount(0);

  await page.getByLabel('Channel link, handle, or ID').fill('@test-kitchen');
  await page.getByRole('button', { name: 'Check my channel' }).click();
  await expect(
    page.getByRole('heading', {
      level: 2,
      name: 'This thumbnail feels like Test Kitchen.',
    }),
  ).toBeVisible();
  await expect(page.getByAltText('Thumbnail being tested')).toBeVisible();
  await expect
    .poll(() =>
      page.getByAltText('Thumbnail being tested').evaluate(
        (image) => (image as HTMLImageElement).naturalWidth,
      ),
    )
    .toBeGreaterThan(0);
  const recentThumbnail = page.getByAltText('A recent upload');
  await expect(recentThumbnail).toBeVisible();
  await expect
    .poll(() =>
      recentThumbnail.evaluate(
        (image) => (image as HTMLImageElement).naturalWidth,
      ),
    )
    .toBeGreaterThan(0);
  await expect(page.getByText('This draft', { exact: true })).toHaveCount(0);
  await expect(page.locator('.v5-channel-strip .v5-track.state-unusual')).toHaveCount(0);
  await expect(page.locator('.v5-channel-strip .v5-track-marker')).toHaveAttribute(
    'style',
    /92%/,
  );
  await expect(
    page.locator('.v5-channel-strip .v5-track-marker > small'),
  ).toHaveText('Your thumbnail');
  await expect(
    page.locator('.v5-channel-strip .v5-track-marker > i'),
  ).toBeVisible();
  const testedWidth = await page
    .locator('.v5-channel-filmstrip .filmstrip-item.is-draft')
    .evaluate((element) => element.getBoundingClientRect().width);
  const recentWidth = await page
    .locator('.v5-channel-filmstrip .filmstrip-item:not(.is-draft)')
    .first()
    .evaluate((element) => element.getBoundingClientRect().width);
  expect(testedWidth).toBeGreaterThan(recentWidth);

  const horizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(horizontalOverflow).toBe(false);
  await expectNoSeriousViolations(page);
});

test('built-in sample opens a complete report without an upload', async ({ page }) => {
  await mockCreatorReport(page);
  await page.goto('/');

  await page
    .getByRole('button', { name: 'Test with the Education sample' })
    .click();

  await expect(page).toHaveURL(/\/report$/);
  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'How it will look on YouTube',
    }),
  ).toBeVisible();
  await expect(page.getByText('Has this universe existed before?').first()).toBeVisible();
});

test('channel comparison starts only after the report is visible', async ({ page }) => {
  let releaseChannel: (() => void) | undefined;
  const channelGate = new Promise<void>((resolve) => {
    releaseChannel = resolve;
  });

  await page.route('**/api/proxy?*', async (route) => {
    const path = new URL(route.request().url()).searchParams.get('path');
    if (path === '/v5/channel-context') {
      await channelGate;
    }
    const payload =
      path === '/v1/attention/score'
        ? attentionScoreFixture()
        : path === '/v5/channel-context'
          ? channelContextFixture()
          : v5AnalysisFixture();
    await route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(payload),
    });
  });

  await page.goto('/');
  await page.getByLabel('Video title').fill('One shared title');
  await page.getByLabel('YouTube channel').fill('@test-kitchen');
  await page.locator('input[type="file"]').setInputFiles({
    name: 'draft.png',
    mimeType: 'image/png',
    buffer: ONE_PIXEL_PNG,
  });
  await page.getByRole('button', { name: 'Show me the report' }).click();

  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'How it will look on YouTube',
    }),
  ).toBeVisible();
  await expect(
    page.getByRole('heading', {
      level: 2,
      name: 'Comparing with @test-kitchen',
    }),
  ).toBeVisible();

  releaseChannel?.();
  await expect(
    page.getByRole('heading', {
      level: 2,
      name: 'This thumbnail feels like Test Kitchen.',
    }),
  ).toBeVisible();
});

test('sample A/B comparison lives on its own page', async ({ page }) => {
  await mockCreatorReport(page);
  await page.goto('/ab-test');

  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'Same idea. Two visual hooks.',
    }),
  ).toBeVisible();
  await page.getByRole('button', { name: 'Run sample A/B' }).click();

  await expect(
    page.getByRole('heading', {
      level: 1,
      name: 'Here is where the two drafts feel different',
    }),
  ).toBeVisible();
  await expect(page.getByAltText('Thumbnail A')).toBeVisible();
  await expect(page.getByAltText('Thumbnail B')).toBeVisible();
});

test('findings 02 stays inside the desktop viewport', async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 900 });
  await page.goto('/findings');

  await expect(page.locator('.story-beat-position')).toBeVisible();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth,
  );
  expect(overflow).toBe(false);
  await expect(page.locator('.story-position-grid.is-desktop')).toHaveCount(1);
});

test('favicon and author structured data are published', async ({ page }) => {
  await page.goto('/');

  await expect(page.locator('link[rel~="icon"]').first()).toHaveAttribute(
    'href',
    /icon\.svg/,
  );
  const jsonLd = await page
    .locator('script[type="application/ld+json"]')
    .evaluateAll((scripts) =>
      scripts.map((script) => JSON.parse(script.textContent || '{}')),
    );
  const graph = jsonLd.flatMap((entry) => entry['@graph'] ?? []);
  const person = graph.find((entry) => entry['@type'] === 'Person');
  expect(person).toMatchObject({
    name: 'Jan Paul Fernandez',
    email: 'mailto:jpaul.fernandez18@gmail.com',
    url: 'https://janpaulfernandez.com',
    sameAs: ['https://www.instagram.com/goofffball/'],
  });
});

test('a smaller category reference still shows its available creator result', async ({
  page,
}) => {
  const analysis = v5AnalysisFixture();
  analysis.report.category_fit = {
    available: false,
    reason:
      'This category does not yet have enough measured channels for a fair category comparison.',
    category: 'news_politics',
    label: 'News and politics',
    fit_mass: 0.03,
    counts: {
      percentile: 1,
      per_hundred_more_typical: 99,
      per_hundred_less_typical: 1,
      reference_rows: 398,
      reference_channels: 6,
      median: 0.14,
    },
    state: 'unusual',
  };
  await mockCreatorReport(page, analysis);
  await page.goto('/');
  await page.getByLabel('Video title').fill('News update explained');
  await page.getByLabel('Category').selectOption('news_politics');
  await page.locator('input[type="file"]').setInputFiles({
    name: 'news.png',
    mimeType: 'image/png',
    buffer: ONE_PIXEL_PNG,
  });
  await page.getByRole('button', { name: 'Show me the report' }).click();

  await expect(
    page.getByRole('heading', {
      level: 2,
      name: 'Your thumbnail takes a different direction from most News and politics videos.',
    }),
  ).toBeVisible();
  await expect(page.getByText(/could not finish the News and politics/i)).toHaveCount(0);
});

test('creator report keeps technical journal material off the page', async ({ page }) => {
  await mockCreatorReport(page);
  await page.goto('/');
  await page.getByLabel('Video title').fill('One shared title');
  await page.locator('input[type="file"]').setInputFiles({
    name: 'draft.png',
    mimeType: 'image/png',
    buffer: ONE_PIXEL_PNG,
  });
  await page.getByRole('button', { name: 'Show me the report' }).click();

  const reportText = await page.locator('.creator-report').innerText();
  for (const hiddenTerm of [
    'model version',
    'held-out',
    'regression',
    'classification',
    'artifact',
    'coverage',
  ]) {
    expect(reportText.toLowerCase()).not.toContain(hiddenTerm);
  }
});

test('legacy scoring explanation redirects to the definitive research journey', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 900 });
  await page.goto('/how-we-score');

  await expect(page).toHaveURL(/\/methodology$/);
  await expect(
    page.getByRole('heading', { level: 1, name: 'Thumbnails and our subconscious mind.' }),
  ).toBeVisible();
  await expect(page.getByText('What comes next', { exact: true }).first()).toBeVisible();

  const horizontalOverflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(horizontalOverflow).toBe(false);
  await expectNoSeriousViolations(page);
});

for (const count of [2, 3] as const) {
  test(`${count}-candidate ranking keeps rubric and performance order separate`, async ({ page }) => {
    await page.setViewportSize({ width: count === 3 ? 375 : 1100, height: 900 });
    await mockJson(page, rankingFixture(count));
    await page.goto('/compare');
    await page.getByLabel('Channel handle or ID').fill('@test');
    await page.getByLabel('Shared video title').fill('One shared title');
    await uploadCandidates(page, count);
    await page.getByRole('button', { name: `Compare ${count} candidates` }).click();

    await expect(page.locator('.candidate-result')).toHaveCount(count);
    await expect(page.getByText('Criterion-difference heatmap')).toBeVisible();
    await expect(page.getByText('Performance ordering')).toBeVisible();
    await expect(page.getByText('Empirical prediction is withheld')).toBeVisible();
    await expectNoSeriousViolations(page);
  });
}

test('channel assessor separates observed and rubric rankings', async ({ page }) => {
  await mockJson(page, profileFixture());
  await page.goto('/channel/%40test');

  await expect(page.getByRole('heading', { level: 1, name: 'Test Channel' })).toBeVisible();
  await expect(page.locator('.filmstrip-item')).toHaveCount(3);
  await expect(page.getByText('Observed performance', { exact: true }).first()).toBeVisible();
  await expect(page.getByText('Design rubric', { exact: true }).first()).toBeVisible();
  await expect(page.locator('.scatter-point')).toHaveCount(3);
  await page.getByRole('button', { name: 'Design rubric' }).click();
  await expect(page.locator('.upload-table tbody tr').first()).toContainText('Measured upload 3');
  await expectNoSeriousViolations(page);
});
