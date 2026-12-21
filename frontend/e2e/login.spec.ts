import { expect, test } from '@playwright/test'

const session = {
  access_token: 'e2e-token',
  user: { id: 'user-e2e', full_name: 'Usuario de prueba', email: 'owner@example.test' },
  business: { id: 'business-e2e', name: 'Piscícola E2E', role: 'OWNER' },
}

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = route.request().url()
    if (url.includes('/auth/login')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(session) })
      return
    }
    if (url.includes('/cash-accounts')) {
      await route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ currency: 'COP', accounts: [], movements: [], total_balance: '0.00' }),
      })
      return
    }
    if (url.includes('/reports/income-statement')) {
      await route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ revenue: '0.00', total_costs: '0.00', operating_expenses: '0.00' }),
      })
      return
    }
    if (url.includes('/financial-documents')) {
      await route.fulfill({
        status: 200, contentType: 'application/json',
        body: JSON.stringify({ items: [], outstanding_total: '0.00' }),
      })
      return
    }
    if (url.includes('/integrations/biofloc/status')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ cycles: [] }) })
      return
    }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
  })
})

test('login opens the financial dashboard and displays the active business', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Tu operación, bajo control.' })).toBeVisible()
  await page.getByLabel('Correo electrónico').fill('owner@example.test')
  await page.getByLabel('Contraseña').fill('correct-password')
  await page.getByRole('button', { name: 'Iniciar sesión' }).click()

  await expect(page.getByRole('heading', { name: 'Panel principal' })).toBeVisible()
  await expect(page.getByText('Piscícola E2E')).toBeVisible()
  await expect(page.getByText('RESUMEN FINANCIERO')).toBeVisible()
  await expect(page.getByText('Saldo disponible')).toBeVisible()
})

test('login shows a readable error when credentials are rejected', async ({ page }) => {
  await page.unroute('**/api/v1/**')
  await page.route('**/api/v1/auth/login', async (route) => {
    await route.fulfill({
      status: 401, contentType: 'application/json',
      body: JSON.stringify({ detail: 'Correo o contraseña incorrectos.' }),
    })
  })
  await page.goto('/')
  await page.getByLabel('Correo electrónico').fill('owner@example.test')
  await page.getByLabel('Contraseña').fill('wrong-password')
  await page.getByRole('button', { name: 'Iniciar sesión' }).click()
  await expect(page.getByText('Correo o contraseña incorrectos.')).toBeVisible()
})
