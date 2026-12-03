import { expect, test } from '@playwright/test'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { apiToken, SAMPLE_REPORTS, signIn, signOut } from './helpers'

/** Existing AIRA features keep working with the new authentication: real models (Ollama + Whisper), real RAG. */
test.describe('regression: existing AIRA features', () => {
  test('returning patient: dashboard, health record, consultations, reports', async ({ page }) => {
    await signIn(page, '/login', 'priya@aira.demo')
    await expect(page.getByRole('heading', { name: /, Priya$/ })).toBeVisible()
    await expect(page.getByText('Asthma').first()).toBeVisible() // health snapshot from the seeded history
    const nav = page.getByRole('navigation', { name: 'main' }).first()
    await nav.getByRole('link', { name: 'health record' }).click()
    await expect(page.getByRole('heading', { name: 'health record' })).toBeVisible()
    await expect(page.getByText('Asthma').first()).toBeVisible()
    await nav.getByRole('link', { name: 'Consultation History', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Consultation History' })).toBeVisible()
    await page.locator('main a[href^="/consult/"]:not([href="/consult/new"])').first().click()
    await expect(page).toHaveURL(/\/consult\/\d+$/)
    await nav.getByRole('link', { name: 'reports' }).click()
    await expect(page.getByRole('heading', { name: 'Medical Reports', exact: true })).toBeVisible()
  })

  test('report upload and text analysis', async ({ page }) => {
    await signIn(page, '/login', 'arjun@aira.demo')
    await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'reports' }).click()
    const title = `E2E CBC ${Date.now()}`
    await page.getByLabel(/title/i).fill(title)
    await page.locator('input[type=file]').setInputFiles(join(SAMPLE_REPORTS, 'cbc.pdf'))
    await page.getByRole('button', { name: 'upload' }).click()
    await expect(page.getByText(title)).toBeVisible()
    await expect(page.getByRole('button', { name: 'ask aira' }).first()).toBeVisible() // text was extracted
    await signOut(page)
  })

  test('knowledge base retrieval (RAG)', async ({ request }) => {
    test.setTimeout(240_000)
    const t = await apiToken(request, 'priya@aira.demo')
    // ingestion runs in the background after start-up; wait for it
    let results: { title: string; score: number }[] = []
    for (let i = 0; i < 60 && !results.length; i++) {
      const r = await request.get('/api/knowledge/search?q=warning%20signs%20of%20dengue&k=3', { headers: { Authorization: `Bearer ${t}` } })
      expect(r.status()).toBe(200)
      results = (await r.json()).results
      if (!results.length) await new Promise((res) => setTimeout(res, 3000))
    }
    expect(results.length).toBeGreaterThan(0)
    expect(JSON.stringify(results).toLowerCase()).toContain('dengue')
  })

  test('AI consultation with the local model', async ({ page }) => {
    test.setTimeout(420_000)
    await signIn(page, '/login', 'arjun@aira.demo')
    await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'new consultation' }).click()
    await page.getByLabel('Message to AIRA').fill('I have had a sore throat and a mild cough for two days. No fever.')
    await page.getByLabel('Send').click()
    await expect(page).toHaveURL(/\/consult\/\d+$/, { timeout: 60_000 })
    // the assistant's reply arrives (real LLM, can take a while on a laptop)
    await expect(page.getByLabel('Message to AIRA')).toBeEnabled({ timeout: 400_000 })
    await expect(page.getByLabel('Message to AIRA')).toHaveAttribute('placeholder', 'Describe how you feel…', { timeout: 400_000 })
    const t = await apiToken(page.request, 'arjun@aira.demo')
    const id = page.url().split('/').pop()
    const detail = await (await page.request.get(`/api/consultations/${id}`, { headers: { Authorization: `Bearer ${t}` } })).json()
    const roles = detail.messages.map((m: { role: string }) => m.role)
    expect(roles).toContain('assistant')
  })

  test('voice: speech-to-text with Whisper', async ({ request }) => {
    test.setTimeout(240_000)
    const dir = mkdtempSync(join(tmpdir(), 'aira-voice-'))
    const file = join(dir, 'speech.aiff')
    execFileSync('say', ['-o', file, 'I have a headache and a fever since yesterday'])
    const t = await apiToken(request, 'priya@aira.demo')
    const r = await request.post('/api/voice/transcribe', {
      headers: { Authorization: `Bearer ${t}` },
      multipart: { audio: { name: 'speech.aiff', mimeType: 'audio/aiff', buffer: readFileSync(file) }, language: 'en' },
      timeout: 230_000,
    })
    expect(r.status(), await r.text()).toBe(200)
    expect((await r.json()).text.toLowerCase()).toContain('headache')
  })

  test('approved doctor reviews a consenting patient', async ({ page }) => {
    await signIn(page, '/for-doctors/login', 'doctor@aira.demo')
    await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'Patient Records', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Patients' })).toBeVisible()
    await page.getByText('Priya Sharma').first().click()
    await expect(page).toHaveURL(/\/doctor\/patients\/\d+$/)
    await expect(page.getByText('Asthma').first()).toBeVisible()
    await signOut(page)
  })
})
