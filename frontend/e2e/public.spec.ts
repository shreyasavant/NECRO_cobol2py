import { expect, test } from '@playwright/test'

// Acceptance test for the PUBLIC demo: a fresh browser completes the guided flow with no login or API key.
// Run: NECRO_E2E_URL=https://<host> npx playwright test e2e/public.spec.ts
test.skip(!process.env.NECRO_E2E_URL, 'public spec needs NECRO_E2E_URL')

test('guided public demo end to end', async ({ page }) => {
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto('/')
  await expect(page.getByTestId('health-badge')).toContainText('PUBLIC DEMO')
  await page.getByTestId('start-demo').click()

  // Step 2: real COBOL and Python outputs for the same ordinary input
  await page.getByTestId('execute-both').click()
  await expect(page.getByText('COBOL OUT-REC').first()).toBeVisible()
  await expect(page.getByText(/MATCH · byte-identical|MISMATCH/).first()).toBeVisible()

  // Step 3: randomized differential testing finds a minimized counterexample
  await page.getByTestId('run-tests').click()
  await expect(page.getByTestId('counterexample').first()).toBeVisible({ timeout: 240_000 })
  await expect(page.getByText('Behavioral discrepancy found').first()).toBeVisible()

  // Step 4: apply pre-reviewed repairs until validated
  for (let i = 0; i < 4; i++) {
    if (await page.getByTestId('final-label').filter({ hasText: 'Behaviorally validated on executed tests' }).count()) break
    const btn = page.getByTestId('apply-repair')
    await expect(btn).toBeEnabled({ timeout: 240_000 })
    await btn.click()
    await expect(page.getByTestId('repair-card').nth(i)).toBeVisible({ timeout: 240_000 })
    await page.waitForFunction(() => !document.body.innerText.includes('working:'), null, { timeout: 240_000 })
  }
  await expect(page.getByText('PRE-REVIEWED · not live AI').first()).toBeVisible()
  await expect(page.getByTestId('final-label')).toHaveText('Behaviorally validated on executed tests')

  // Step 5: the downloaded report carries hashes, seeds and counts
  const [dl] = await Promise.all([page.waitForEvent('download'), page.getByTestId('download-report').click()])
  const text = await (await dl.createReadStream())?.toArray().then((c) => Buffer.concat(c as Buffer[]).toString())
  const report = JSON.parse(text ?? '{}')
  expect(report.status.label).toBe('Behaviorally validated on executed tests')
  expect(report.program.cobol_sha256).toMatch(/^[0-9a-f]{64}$/)
  expect(report.seeds.development).toBe(1)
  expect(report.totals.executed_cases).toBeGreaterThan(1000)
  expect(report.live_ai).toBeNull()
  expect(errors).toEqual([])
})
