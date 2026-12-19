import { expect, test } from '@playwright/test';

const suspicious = '<script>window.catalogExecuted = true</script><img src=x onerror="window.catalogExecuted = true">';
const repositories = [
  { full_name: 'acme/guide', html_url: 'https://github.com/acme/guide', description: 'A web guide',
    types: ['book'], subjects: ['web'], stargazers_count: 10, starred_at: '2026-01-02T00:00:00Z' },
  { full_name: 'acme/builder', html_url: 'https://github.com/acme/builder', description: 'Web tooling',
    types: ['tool'], subjects: ['web'], stargazers_count: 300, starred_at: '2026-01-01T00:00:00Z', language: 'JavaScript' },
  { full_name: 'example/assistant', html_url: 'https://github.com/example/assistant', description: suspicious,
    types: ['tool'], subjects: ['AI'], stargazers_count: 20, starred_at: '2026-01-03T00:00:00Z' },
].map(repo => ({ topics: [], language: null, ...repo }));
const catalog = { updated_at: '2026-01-04T00:00:00Z', taxonomy: { types: ['book', 'tool'], subjects: ['AI', 'web'] }, repositories };

test('combines keyboard-accessible filters, sorts, and resets empty results', async ({ page }) => {
  await page.route('**/catalog.json', route => route.fulfill({ json: catalog }));
  await page.goto('/');
  const search = page.getByRole('searchbox', { name: 'Search repositories' });
  const sort = page.getByLabel('Sort by');
  const tools = page.getByRole('group', { name: 'Type', exact: true }).getByRole('checkbox', { name: 'tool' });
  const web = page.getByRole('group', { name: 'Subject', exact: true }).getByRole('checkbox', { name: 'web' });
  const resultNames = page.getByRole('article').getByRole('heading');
  await expect(resultNames).toHaveText(['example/assistant', 'acme/guide', 'acme/builder']);
  await expect(page.locator('time')).toHaveAttribute('datetime', catalog.updated_at);

  await search.fill('acme');
  await search.press('Tab');
  await expect(sort).toBeFocused();
  await tools.focus();
  await tools.press('Space');
  await web.check();
  await expect(resultNames).toHaveText(['acme/builder']);
  await expect(page.getByRole('link', { name: 'acme/builder' })).toHaveAttribute('href', 'https://github.com/acme/builder');
  await page.getByRole('button', { name: 'Remove Type: tool' }).click();
  await expect(tools).not.toBeChecked();
  await expect(tools).toBeFocused();
  await sort.selectOption('stars');
  await expect(resultNames).toHaveText(['acme/builder', 'acme/guide']);

  await search.fill('missing');
  await expect(page.getByText('No repositories match your filters.')).toBeVisible();
  await page.getByRole('button', { name: 'Reset search and filters' }).click();
  await expect(resultNames).toHaveText(['acme/builder', 'example/assistant', 'acme/guide']);
  await expect(search).toBeFocused();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize().width);
});

test('renders untrusted description as visible text, not elements', async ({ page }) => {
  await page.route('**/catalog.json', route => route.fulfill({ json: catalog }));
  await page.goto('/');
  const card = page.getByRole('article').filter({ hasText: 'example/assistant' });
  await expect(card.getByText(suspicious, { exact: true })).toBeVisible();
  await expect(card.locator('script, img')).toHaveCount(0);
  expect(await page.evaluate(() => window.catalogExecuted)).toBeUndefined();
});

test('shows a clear error when catalog data is unavailable', async ({ page }) => {
  await page.route('**/catalog.json', route => route.fulfill({ status: 503 }));
  await page.goto('/');
  await expect(page.getByRole('alert')).toContainText('Could not load the catalog');
  await expect(page.getByRole('article')).toHaveCount(0);
});
