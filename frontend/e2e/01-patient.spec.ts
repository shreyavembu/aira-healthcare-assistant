import { expect, test } from '@playwright/test'
import { enterCode, latestCode, logSize, signIn, signOut, uniqueEmail } from './helpers'

test.describe('patient journey', () => {
  test('landing page offers separate patient and doctor journeys', async ({ page }) => {
    await page.goto('/')
    await expect(page).toHaveURL(/\/welcome$/)
    await expect(page.getByRole('heading', { name: 'i’m a patient' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'i’m a doctor' })).toBeVisible()
    await page.getByRole('link', { name: 'apply as a doctor' }).click()
    await expect(page).toHaveURL(/\/for-doctors\/register$/)
    await page.goto('/welcome')
    await page.getByRole('link', { name: 'create patient account' }).click()
    await expect(page.getByRole('heading', { name: 'Create your patient account' })).toBeVisible()
  })

  test('register, verify email with OTP, use dashboard, sign out and back in', async ({ page }) => {
    const email = uniqueEmail('patient')
    await page.goto('/register')
    await page.getByLabel('Full name').fill('E2E Patient')
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password').fill('password123')
    await page.getByText('Required:').click() // consent checkbox
    const before = logSize()
    await page.getByRole('button', { name: 'Create account' }).click()

    await expect(page).toHaveURL(/\/verify-email$/)
    await expect(page.getByRole('status')).toContainText(email)
    await expect(page.getByLabel('email')).toHaveValue(email)
    await expect(page.getByRole('button', { name: /resend code in \d+s/i })).toBeDisabled()  // cooldown shown

    // wrong code: clear error, attempts left
    const code = await latestCode(email, before)
    await enterCode(page, code === '000000' ? '111111' : '000000')
    await expect(page.getByRole('alert')).toContainText('Incorrect code. 4 attempts left.')

    await enterCode(page, code)
    await expect(page).toHaveURL(/\/$/)
    await expect(page.getByRole('heading', { name: /, E2E$/ })).toBeVisible()
    const nav = page.getByRole('navigation', { name: 'main' }).first()
    for (const item of ['New Consultation', 'Consultation History', 'Health Record', 'Medical Reports', 'Profile']) {
      await expect(nav.getByRole('link', { name: item, exact: true })).toBeVisible()
    }
    await expect(nav.getByRole('link', { name: 'administration' })).toHaveCount(0)
    await expect(nav.getByRole('link', { name: 'review queue' })).toHaveCount(0)

    // session survives a reload
    await page.reload()
    await expect(page.getByRole('heading', { name: /, E2E$/ })).toBeVisible()

    // the code cannot be used twice: after sign-out, the verify page sends the user to sign in
    await signOut(page)
    await page.goto('/verify-email')
    await page.getByLabel('email').fill(email)
    await enterCode(page, code)
    await expect(page).toHaveURL(/\/login$/)

    await signIn(page, '/login', email, 'password123')
    await expect(page.getByRole('heading', { name: /, E2E$/ })).toBeVisible()

    // patients are kept out of admin and doctor pages (UI); the API refuses too (see security spec)
    await page.goto('/admin')
    await expect(page).toHaveURL(/\/$/)
    await page.goto('/doctor/patients')
    await expect(page).toHaveURL(/\/$/)
    await signOut(page)
  })

  test('duplicate email and wrong portal are explained', async ({ page }) => {
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Someone')
    await page.getByLabel('Email').fill('priya@aira.demo')
    await page.getByLabel('Password').fill('password123')
    await page.getByText('Required:').click()
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByRole('alert')).toContainText('already exists')

    await signIn(page, '/for-doctors/login', 'priya@aira.demo')
    await expect(page.getByRole('alert')).toContainText('This is a patient account')
    await page.getByRole('link', { name: 'go to the right sign-in page' }).click()
    await expect(page).toHaveURL(/\/login$/)

    await signIn(page, '/login', 'priya@aira.demo', 'wrong-password')
    await expect(page.getByRole('alert')).toContainText('Incorrect email or password')
  })

  test('unverified account signing in is taken to the code page', async ({ page }) => {
    const email = uniqueEmail('later')
    await page.goto('/register')
    await page.getByLabel('Full name').fill('Verify Later')
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password').fill('password123')
    await page.getByText('Required:').click()
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page).toHaveURL(/\/verify-email$/)
    const code = await latestCode(email)

    await signIn(page, '/login', email, 'password123')
    await expect(page).toHaveURL(/\/verify-email$/)
    await expect(page.getByRole('status')).toContainText('Please verify your email first')
    await enterCode(page, code) // within the cooldown no new code was sent, so the first one still works
    await expect(page.getByRole('heading', { name: /, Verify$/ })).toBeVisible()
  })
})
