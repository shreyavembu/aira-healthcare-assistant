import { expect, test } from '@playwright/test'
import { apiToken, signIn, signOut } from './helpers'

const auth = (t: string) => ({ Authorization: `Bearer ${t}` })

/** Appointment booking: the seeded demo doctor (Dr. Meera Iyer) has open times for the next 7 days. */
test.describe('appointment booking', () => {
  test('patient books a time, sees it, and the doctor sees it in My Calendar', async ({ page }) => {
    await signIn(page, '/login', 'arjun@aira.demo')
    await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'Book Appointment', exact: true }).click()
    await expect(page.getByRole('heading', { name: 'Book Appointment', exact: true })).toBeVisible()
    await page.getByRole('list', { name: 'doctors' }).getByRole('button', { name: /Dr\. Meera Iyer/ }).click()
    await page.getByRole('group', { name: 'days' }).getByRole('button').first().click()
    await page.getByRole('group', { name: 'times' }).getByRole('button').first().click()
    await page.getByLabel('Reason for the appointment').fill('Recurring headaches for two weeks')
    await page.getByText('Share my AIRA consultations and medical reports').click()
    await page.getByRole('button', { name: 'Confirm Appointment' }).click()
    await expect(page.getByRole('heading', { name: 'Appointment Confirmed' })).toBeVisible()
    await expect(page.getByRole('status')).toContainText('Dr. Meera Iyer')

    await page.getByRole('button', { name: 'View My Appointments' }).click()
    const row = page.getByTestId('appointment').first()
    await expect(row).toContainText('Dr. Meera Iyer')
    await expect(row).toContainText('Recurring headaches for two weeks')
    await expect(row).toContainText('Booked')
    await signOut(page)

    await signIn(page, '/for-doctors/login', 'doctor@aira.demo')
    await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'My Calendar' }).click()
    await expect(page.getByRole('heading', { name: 'My Calendar' })).toBeVisible()
    const upcoming = page.getByRole('list', { name: 'upcoming appointments' })
    await expect(upcoming).toContainText('Arjun Mehta')
    await expect(upcoming).toContainText('Recurring headaches for two weeks')
    await expect(upcoming).toContainText('Patient shared their AIRA records')
    await signOut(page)
  })

  test('the same time cannot be booked twice, and only approved doctors are offered', async ({ request }) => {
    const doctor = await apiToken(request, 'doctor@aira.demo')
    const priya = await apiToken(request, 'priya@aira.demo')
    const mine = await (await request.get('/api/doctor/appointments', { headers: auth(doctor) })).json()
    const taken = mine.find((a: { status: string }) => a.status === 'booked')
    const from = new Date(Date.now() - 86_400_000).toISOString(), to = new Date(Date.now() + 14 * 86_400_000).toISOString()
    const cal = await (await request.get(`/api/doctor/calendar?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`, { headers: auth(doctor) })).json()
    const slot = cal.slots.find((s: { appointment_id: number | null }) => s.appointment_id === taken.id)
    const r = await request.post('/api/appointments', { headers: auth(priya), data: { slot_id: slot.id } })
    expect(r.status()).toBe(409)

    const doctors = await (await request.get('/api/appointments/doctors', { headers: auth(priya) })).json()
    const names = doctors.map((d: { full_name: string }) => d.full_name)
    expect(names).toContain('Dr. Meera Iyer')
    expect(names).not.toContain('Dr. Ravi Menon')  // pending applicant: not bookable
    const pending = await apiToken(request, 'dr.ravi@aira.demo')
    expect((await request.get(`/api/doctor/calendar?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`, { headers: auth(pending) })).status()).toBe(403)
  })
})
