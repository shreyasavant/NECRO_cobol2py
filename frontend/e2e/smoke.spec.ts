import { expect, test } from '@playwright/test'

// Requires the backend on :8000 (cd repo && backend/.venv/bin/uvicorn necro.api.app:app --port 8000).
test('seeded banking run drives the pipeline and shows the report', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('Bring dead code back to life. Prove it still behaves the same.')).toBeVisible()
  await expect(page.getByTestId('health-badge')).toContainText(/sandbox: (DOCKER|LOCAL)/)

  await page.getByLabel('Program', { exact: true }).selectOption('banking')
  await expect(page.getByText('SEEDED DEMONSTRATION SCENARIO').first()).toBeVisible()
  await page.getByRole('button', { name: 'Start run' }).click()

  await expect(page.getByTestId('node-LEGACY')).toHaveAttribute('data-status', /running|done/, { timeout: 30_000 })
  await expect(page.getByTestId('run-outcome')).toContainText('VALIDATED', { timeout: 150_000 })
  await expect(page.getByTestId('node-AUDIT')).toHaveAttribute('data-status', 'done')
  await expect(page.getByTestId('loop-indicator')).toBeVisible()

  await page.getByRole('link', { name: 'Report' }).click()
  await expect(page.getByTestId('status-label')).toHaveText('Behaviorally validated on executed tests')
})
