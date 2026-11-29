import { expect, type APIRequestContext, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
export const LOG = join(HERE, '.tmp', 'backend.log')
export const SAMPLE_REPORTS = join(HERE, '..', '..', 'docs', 'sample_reports')
export const DEMO_PASSWORD = 'demo1234'

/** A unique email per run so journeys never collide. */
export const uniqueEmail = (prefix: string) => `${prefix}.${Date.now()}${Math.floor(Math.random() * 1000)}@example.com`

/** Newest 6-digit code emailed to `email`, read from the development email log (console backend). */
export async function latestCode(email: string, after = 0): Promise<string> {
  for (let i = 0; i < 40; i++) {
    const log = readFileSync(LOG, 'utf8')
    const re = new RegExp(`To: ${email.replace(/[.+]/g, '\\$&')}\\nSubject: Your AIRA verification code[\\s\\S]*?code is: (\\d{6})`, 'g')
    const codes = [...log.matchAll(re)].filter((m) => (m.index ?? 0) >= after).map((m) => m[1])
    if (codes.length) return codes[codes.length - 1]
    await new Promise((r) => setTimeout(r, 250))
  }
  throw new Error(`no verification email for ${email} in ${LOG}`)
}

export const logSize = () => readFileSync(LOG, 'utf8').length

/** Emails (subject lines) sent to `email` according to the development email log. */
export function emailSubjects(email: string): string[] {
  const log = readFileSync(LOG, 'utf8')
  const re = new RegExp(`To: ${email.replace(/[.+]/g, '\\$&')}\\nSubject: (.*)`, 'g')
  return [...log.matchAll(re)].map((m) => m[1])
}

export async function signIn(page: Page, path: string, email: string, password = DEMO_PASSWORD) {
  await page.goto(path)
  await page.getByLabel('email').fill(email)
  await page.getByLabel('password').fill(password)
  await page.getByRole('button', { name: 'sign in' }).click()
}

export async function signOut(page: Page) {
  await page.getByRole('button', { name: 'sign out' }).first().click()
  await expect(page).toHaveURL(/\/welcome$/)
}

export async function enterCode(page: Page, code: string) {
  await page.getByLabel('verification code').fill(code)
  await page.getByRole('button', { name: 'verify and continue' }).click()
}

/** API login helper for authorisation checks that bypass the UI. */
export async function apiToken(request: APIRequestContext, email: string, password = DEMO_PASSWORD): Promise<string> {
  const r = await request.post('/api/auth/login', { data: { email, password } })
  expect(r.status(), await r.text()).toBe(200)
  return (await r.json()).access_token
}
