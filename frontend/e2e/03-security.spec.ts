import { expect, test } from '@playwright/test'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { apiToken } from './helpers'

const DOCS = join(dirname(fileURLToPath(import.meta.url)), '.tmp', 'doctor_documents')
const auth = (t: string) => ({ Authorization: `Bearer ${t}` })

/** Calls the API directly, bypassing the UI, to confirm the backend enforces every rule on its own. */
test.describe('backend authorisation (direct API calls)', () => {
  test('pending doctor is refused by every clinical endpoint', async ({ request }) => {
    const t = await apiToken(request, 'dr.ravi@aira.demo')
    for (const path of ['/api/doctor/patients', '/api/doctor/review-queue', '/api/doctor/patients/1', '/api/consultations/1',
      '/api/consultations/1/recommendation', '/api/reports/1/file', '/api/analytics/system']) {
      const r = await request.get(path, { headers: auth(t) })
      expect(r.status(), path).toBe(403)
      expect((await r.json()).detail.code, path).toBe('doctor_not_approved')
    }
    const me = await request.get('/api/doctor-application', { headers: auth(t) })
    expect(me.status()).toBe(200)
    expect((await me.json()).status).toBe('pending')
  })

  test('patients and doctors cannot reach admin endpoints; nobody without a token can', async ({ request }) => {
    const patient = await apiToken(request, 'priya@aira.demo')
    const doctor = await apiToken(request, 'doctor@aira.demo')
    for (const path of ['/api/admin/users', '/api/admin/audit', '/api/admin/doctor-applications', '/api/admin/doctor-applications/summary']) {
      expect((await request.get(path, { headers: auth(patient) })).status(), path).toBe(403)
      expect((await request.get(path, { headers: auth(doctor) })).status(), path).toBe(403)
      expect((await request.get(path)).status(), path).toBe(401)
    }
    expect((await request.post('/api/admin/doctor-applications/1/approve', { headers: auth(doctor), data: {} })).status()).toBe(403)
  })

  test('patients cannot read other patients’ records', async ({ request }) => {
    const priya = await apiToken(request, 'priya@aira.demo')
    const arjun = await apiToken(request, 'arjun@aira.demo')
    const list = await (await request.get('/api/consultations', { headers: auth(priya) })).json()
    expect(list.length).toBeGreaterThan(0)
    const r = await request.get(`/api/consultations/${list[0].id}`, { headers: auth(arjun) })
    expect(r.status()).toBe(404)
  })

  test('credential documents are only served to admins, never by a public URL', async ({ request }) => {
    const admin = await apiToken(request, 'admin@aira.demo')
    const ravi = await apiToken(request, 'dr.ravi@aira.demo')
    const apps = await (await request.get('/api/admin/doctor-applications?status=pending', { headers: auth(admin) })).json()
    const app = apps.find((a: { email: string }) => a.email === 'dr.ravi@aira.demo')
    const detail = await (await request.get(`/api/admin/doctor-applications/${app.id}`, { headers: auth(admin) })).json()
    const url = `/api/admin/doctor-applications/${app.id}/documents/${detail.documents[0].id}`
    const ok = await request.get(url, { headers: auth(admin) })
    expect(ok.status()).toBe(200)
    expect(ok.headers()['content-type']).toBe('application/pdf')
    expect(ok.headers()['cache-control']).toBe('no-store')
    expect((await request.get(url)).status()).toBe(401)
    expect((await request.get(url, { headers: auth(ravi) })).status()).toBe(403) // not even the doctor who uploaded it

    // try to fetch the stored files directly by their on-disk names
    const folder = join(DOCS, `application_${app.id}`)
    for (const name of readdirSync(folder)) {
      const bytes = readFileSync(join(folder, name))
      expect(statSync(join(folder, name)).mode & 0o777).toBe(0o600)
      for (const guess of [`/${name}`, `/storage/doctor_documents/application_${app.id}/${name}`, `/doctor_documents/application_${app.id}/${name}`,
        `/assets/${name}`, `/api/${name}`]) {
        const r = await request.get(guess)
        expect(Buffer.compare(await r.body(), bytes), guess).not.toBe(0)
      }
    }
  })

  test('a forged token is rejected', async ({ request }) => {
    const header = Buffer.from('{"alg":"HS256","typ":"JWT"}').toString('base64url')
    const body = Buffer.from('{"sub":"1","role":"admin"}').toString('base64url')
    const r = await request.get('/api/admin/users', { headers: { Authorization: `Bearer ${header}.${body}.forgedsignature` } })
    expect(r.status()).toBe(401)
  })

  test('UI route guards send pending doctors and patients away from restricted pages', async ({ page }) => {
    await page.goto('/admin/doctor-applications')
    await expect(page).toHaveURL(/\/admin\/login$/)
    await page.goto('/doctor/patients')
    await expect(page).toHaveURL(/\/for-doctors\/login$/)
  })
})
