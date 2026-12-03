import { expect, test, type Browser, type Page } from '@playwright/test'
import { emailSubjects, enterCode, latestCode, signIn, signOut, uniqueEmail } from './helpers'

const PDF = { name: 'registration-certificate.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n') }
const PNG = { name: 'degree.png', mimeType: 'image/png', buffer: Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.alloc(64)]) }

async function registerDoctor(page: Page, email: string, regno: string, name = 'Dr. E2E Kavya') {
  await page.goto('/for-doctors/register')
  // step 1: account (with a validation error first)
  await page.getByRole('button', { name: 'continue' }).click()
  await expect(page.getByRole('alert')).toContainText('Enter your full name')
  await page.getByLabel('Full name (as on your registration)').fill(name)
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Mobile number').fill('+91 98765 43210')
  await page.getByLabel('Password', { exact: true }).fill('password123')
  await page.getByLabel('Confirm password').fill('password124')
  await page.getByRole('button', { name: 'continue' }).click()
  await expect(page.getByRole('alert')).toContainText('do not match')
  await page.getByLabel('Confirm password').fill('password123')
  await page.getByRole('button', { name: 'continue' }).click()
  // step 2: professional details
  await page.getByLabel('Medical registration number').fill(regno)
  await page.getByLabel('Medical council').selectOption('Maharashtra Medical Council')
  await page.getByLabel('Qualifications').fill('MBBS, MD (General Medicine)')
  await page.getByLabel('Specialisation').selectOption('general_medicine')
  await page.getByLabel('Experience (yrs)').fill('8')
  await page.getByLabel('City (optional)').fill('Pune')
  await page.getByRole('button', { name: 'continue' }).click()
  // step 3: documents (an invalid file is refused in the browser; the registration certificate is required)
  await page.getByRole('button', { name: 'continue' }).click()
  await expect(page.getByRole('alert')).toContainText('registration certificate')
  await page.getByTestId('document-input').setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') })
  await expect(page.getByText('only PDF, JPG or PNG files are accepted')).toBeVisible()
  await page.getByTestId('document-input').setInputFiles(PDF)
  await page.getByLabel('document type').selectOption('degree_certificate')
  await page.getByTestId('document-input').setInputFiles(PNG)
  await expect(page.getByRole('list', { name: 'selected documents' }).getByRole('listitem')).toHaveCount(2)
  await page.getByRole('button', { name: 'continue' }).click()
  // step 4: review & declaration
  await expect(page.getByText(regno.toUpperCase())).toBeVisible()
  await page.getByRole('button', { name: 'submit application' }).click()
  await expect(page.getByRole('alert')).toContainText('declaration')
  await page.getByText('I confirm that these details').click()
  await page.getByRole('button', { name: 'submit application' }).click()
  await expect(page).toHaveURL(/\/verify-email$/)
  await enterCode(page, await latestCode(email))
  await expect(page).toHaveURL(/\/$/)
}

async function adminPage(browser: Browser) {
  const ctx = await browser.newContext()
  const page = await ctx.newPage()
  await signIn(page, '/admin/login', 'admin@aira.demo')
  await expect(page.getByText('Administrator Dashboard')).toBeVisible()
  return { ctx, page }
}

async function openApplication(admin: Page, name: string) {
  await admin.goto('/admin/doctor-applications')
  await admin.getByRole('tab', { name: /^all/i }).click()
  await admin.getByRole('link', { name: new RegExp(name) }).first().click()
  await expect(admin.getByRole('heading', { name })).toBeVisible()
}

test.describe('doctor onboarding and admin verification', () => {
  test('register → pending (locked out) → info requested → resubmit → approved → clinical access', async ({ page, browser }) => {
    const email = uniqueEmail('dr.kavya')
    const regno = `MMC/E2E/${Date.now() % 100000}`
    await registerDoctor(page, email, regno)

    // pending doctor: status only, no clinical navigation, clinical URLs redirect
    await expect(page.getByTestId('dashboard-doctor-status')).toHaveText('Under review')
    const nav = page.getByRole('navigation', { name: 'main' }).first()
    await expect(nav.getByRole('link', { name: 'my application' })).toBeVisible()
    for (const hidden of ['Patient Records', 'Review Queue', 'Knowledge Base', 'Analytics']) {
      await expect(nav.getByRole('link', { name: hidden, exact: true })).toHaveCount(0)
    }
    await page.goto('/doctor/patients')
    await expect(page).toHaveURL(/\/application$/)
    await expect(page.getByTestId('application-status')).toHaveText('Under review')
    await expect(page.getByRole('list', { name: 'uploaded documents' }).getByRole('listitem')).toHaveCount(2)
    expect(emailSubjects(email)).toContain('Your AIRA doctor application has been received')

    // admin reviews: sees details, opens a document privately, asks for more information
    const { ctx, page: admin } = await adminPage(browser)
    await openApplication(admin, 'Dr. E2E Kavya')
    await expect(admin.getByText(regno.toUpperCase())).toBeVisible()
    await admin.getByRole('list', { name: 'application documents' }).getByRole('button', { name: 'view' }).first().click()
    await expect(admin.getByTitle('document preview').or(admin.getByRole('img', { name: /degree/ }))).toBeVisible()
    await admin.getByRole('button', { name: 'request more information' }).click()
    await admin.getByLabel(/What does the doctor need/).fill('short')
    await admin.getByRole('button', { name: 'confirm: request more information' }).click()
    await expect(admin.getByRole('alert')).toContainText('at least 10 characters')
    await admin.getByLabel(/What does the doctor need/).fill('Please upload a photo ID that matches the name on your certificate.')
    await admin.getByRole('button', { name: 'confirm: request more information' }).click()
    await expect(admin.getByRole('status')).toContainText('The doctor has been emailed')
    await expect(admin.getByTestId('review-status')).toHaveText('More information needed')

    // doctor sees the request, uploads the document and resubmits
    await page.reload()
    await expect(page.getByTestId('application-status')).toHaveText('More information needed')
    await expect(page.getByText('Please upload a photo ID that matches').first()).toBeVisible()
    expect(emailSubjects(email)).toContain('More information needed for your AIRA doctor application')
    await page.getByLabel('document type').selectOption('identity_proof')
    await page.getByTestId('document-input').setInputFiles({ ...PNG, name: 'photo-id.png' })
    await page.getByRole('button', { name: 'upload' }).click()
    await expect(page.getByRole('status')).toContainText('Documents added')
    await page.getByLabel('Message to the administrator (optional)').fill('Photo ID uploaded.')
    await page.getByRole('button', { name: 'resubmit application' }).click()
    await expect(page.getByTestId('application-status')).toHaveText('Under review')

    // admin approves; history records every step
    await admin.reload()
    await expect(admin.getByTestId('review-status')).toHaveText('Under review')
    const history = admin.getByRole('list', { name: 'verification history' })
    for (const step of ['Application submitted', 'More information requested', 'Document added', 'Resubmitted with more information']) {
      await expect(history.getByText(step, { exact: true })).toBeVisible()
    }
    await admin.getByRole('button', { name: 'Approve', exact: true }).click()
    await admin.getByRole('button', { name: 'confirm: approve' }).click()
    await expect(admin.getByTestId('review-status')).toHaveText('Approved')
    await ctx.close()

    // doctor now has clinical access (status refreshed without signing in again)
    await page.goto('/application')
    await expect(page.getByTestId('application-status')).toHaveText('Approved')
    expect(emailSubjects(email)).toContain('Your AIRA doctor application has been approved')
    await page.goto('/')
    await expect(page.getByText('Doctor Dashboard')).toBeVisible()
    await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'Patient Records', exact: true }).click()
    await expect(page).toHaveURL(/\/doctor\/patients$/)
    await expect(page.getByText('Priya Sharma').first()).toBeVisible() // a seeded patient who consented to share
    await signOut(page)
  })

  test('rejection needs a reason and keeps the doctor out', async ({ page, browser }) => {
    const email = uniqueEmail('dr.rejected')
    await registerDoctor(page, email, `DMC-${Date.now() % 100000}`, 'Dr. E2E Rejected')
    const { ctx, page: admin } = await adminPage(browser)
    await openApplication(admin, 'Dr. E2E Rejected')
    await admin.getByRole('button', { name: 'reject' }).click()
    await admin.getByRole('button', { name: 'confirm: reject' }).click()
    await expect(admin.getByRole('alert')).toContainText('at least 10 characters')
    await admin.getByLabel(/Why is the application not approved/).fill('The registration number is not on the council register.')
    await admin.getByRole('button', { name: 'confirm: reject' }).click()
    await expect(admin.getByTestId('review-status')).toHaveText('Not approved')
    await expect(admin.getByText('No further decisions are possible')).toBeVisible()
    await ctx.close()

    await page.goto('/application')
    await expect(page.getByTestId('application-status')).toHaveText('Not approved')
    await expect(page.getByText('The registration number is not on the council register.').first()).toBeVisible()
    await expect(page.getByRole('button', { name: 'upload' })).toHaveCount(0)
    await page.goto('/doctor/review')
    await expect(page).toHaveURL(/\/application$/)
    expect(emailSubjects(email)).toContain('Update on your AIRA doctor application')
  })

  test('seeded pending applicant and approved demo doctor', async ({ page }) => {
    await signIn(page, '/for-doctors/login', 'dr.ravi@aira.demo')
    await expect(page.getByTestId('dashboard-doctor-status')).toHaveText('Under review')
    await signOut(page)
    await signIn(page, '/for-doctors/login', 'doctor@aira.demo')
    await expect(page.getByText('Doctor Dashboard')).toBeVisible()
    await page.getByRole('navigation', { name: 'main' }).first().getByRole('link', { name: 'review queue' }).click()
    await expect(page).toHaveURL(/\/doctor\/review$/)
    await signOut(page)
  })

  test('admin dashboard shows the application summary and the demo documents open', async ({ page }) => {
    await signIn(page, '/admin/login', 'admin@aira.demo')
    await expect(page.getByRole('heading', { name: 'Doctor Verification' })).toBeVisible()
    await page.getByRole('link', { name: 'Review', exact: true }).click()
    await page.getByRole('link', { name: /Dr\. Ravi Menon/ }).click()
    await page.getByRole('list', { name: 'application documents' }).getByRole('button', { name: 'view' }).first().click()
    await expect(page.getByTitle('document preview')).toBeVisible()
  })
})
