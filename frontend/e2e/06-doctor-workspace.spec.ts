import { expect, test } from '@playwright/test'
import { signIn, signOut } from './helpers'

const PRIVATE = 'Throat mildly inflamed; chest clear on auscultation. (private observation)'
const ASSESSMENT = 'Most likely a viral fever. No signs of a serious infection today.'
const FOLLOW_UP = 'Paracetamol as directed on the pack, fluids and rest. Return if the fever lasts beyond 3 more days.'

/**
 * The complete demonstration journey, with the real local model:
 * consultation -> recommendation -> booking -> doctor workspace -> notes -> completion -> patient sees the follow-up.
 */
test('end-to-end: consultation, booking, doctor notes and patient follow-up', async ({ page }) => {
  test.setTimeout(420_000)
  // 1-3. patient consultation with a doctor recommendation (a fever lasting days triggers it through the safety rules)
  await signIn(page, '/login', 'rahul@aira.demo')
  await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'New Consultation' }).click()
  await page.getByLabel('Message to AIRA').fill('I have had a fever of 39 for four days with body aches. It is not getting better.')
  await page.getByLabel('Send').click()
  await expect(page).toHaveURL(/\/consult\/\d+$/, { timeout: 60_000 })
  const book = page.locator('a[href*="/appointments/book?consultation="]')
  await expect(book).toBeVisible({ timeout: 400_000 })

  // 4. book from the recommendation, sharing records with the doctor
  await book.click()
  await expect(page.getByText('Following your consultation')).toBeVisible()
  await page.getByRole('combobox', { name: 'Specialty' }).selectOption('')  // all specialties: the demo doctor is a general physician
  await page.getByRole('list', { name: 'doctors' }).getByRole('button', { name: /Dr\. Meera Iyer/ }).click()
  await page.getByRole('group', { name: 'days' }).getByRole('button').first().click()
  await page.getByRole('group', { name: 'times' }).getByRole('button').last().click()
  await page.getByText('Share my AIRA consultations and medical reports').click()
  await page.getByRole('button', { name: 'Confirm Appointment' }).click()
  await expect(page.getByRole('heading', { name: 'Appointment Confirmed' })).toBeVisible()
  await signOut(page)

  // 5-9. the doctor sees it, opens it, reviews the AI consultation, writes notes and completes it
  await signIn(page, '/for-doctors/login', 'doctor@aira.demo')
  const list = page.getByRole('list', { name: 'dashboard appointments' })
  await list.getByRole('link', { name: /Rahul Verma/ }).click()
  await expect(page.getByRole('heading', { name: 'Rahul Verma' })).toBeVisible()
  await expect(page.getByTestId('records-access')).toContainText('shared their AIRA records with you for this appointment')
  await expect(page.getByTestId('ai-consultation')).toContainText('fever')
  await expect(page.getByText('AI-generated · not a diagnosis')).toBeVisible()
  await page.getByLabel('Clinical observations').fill(PRIVATE)
  await page.getByLabel('Assessment').fill(ASSESSMENT)
  await page.getByLabel('Follow-up instructions').fill(FOLLOW_UP)
  await page.getByRole('button', { name: 'Mark as Completed' }).click()
  await expect(page.getByRole('status')).toContainText('Appointment completed')
  await signOut(page)

  // 10-11. the patient sees the doctor's assessment and follow-up, but never the private observations
  await signIn(page, '/login', 'rahul@aira.demo')
  await expect(page.getByTestId('dashboard-appointments')).toContainText(FOLLOW_UP)
  await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'My Appointments' }).click()
  await page.getByRole('tab', { name: /Completed/ }).click()
  const notes = page.getByTestId('doctor-notes').first()
  await expect(notes).toContainText('Written by Dr. Meera Iyer')
  await expect(notes).toContainText(ASSESSMENT)
  await expect(notes).toContainText(FOLLOW_UP)
  await expect(page.getByText(PRIVATE)).toHaveCount(0)
  const api = await page.evaluate(async () => (await fetch('/api/appointments', { headers: { Authorization: `Bearer ${localStorage.getItem('aira.token')}` } })).text())
  expect(api).not.toContain('private observation')
  await signOut(page)

  // 12. administration still works and counts appointments
  await signIn(page, '/admin/login', 'admin@aira.demo')
  await expect(page.getByText('Appointments', { exact: true })).toBeVisible()
  await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'Administration' }).click()
  await expect(page.getByRole('heading', { name: 'Administration' })).toBeVisible()
  await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'Doctor Verification' }).click()
  await expect(page.getByRole('heading', { name: 'Doctor Verification' })).toBeVisible()
})
