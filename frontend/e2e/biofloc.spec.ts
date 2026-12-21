import { expect, test } from '@playwright/test'

const session = {
  access_token: 'e2e-token',
  user: { id: 'user-e2e', full_name: 'Usuario de prueba', email: 'owner@example.test' },
  business: { id: 'business-e2e', name: 'Piscícola E2E', role: 'OWNER' },
}

const cycle = {
  source_cycle_id: '2',
  source_tank_id: 'EST-01',
  cycle_code: 'LT-0000-20261014',
  status: 'ACTIVO',
  stocking_date: '2026-10-14',
  closing_date: null,
  direct_cost: '1088187.90',
  harvested_kg: '0',
  sold_kg: '0',
  cost_per_kg: null,
}

const status = {
  connected_configured: true,
  cycles_mirrored: 1,
  cost_snapshots: 1,
  cycles: [cycle],
  source_records: [{ source_entity: 'movimientos_inventario', total: 340, missing_at_source: 0 }],
  last_sync: {
    status: 'SUCCEEDED',
    started_at: '2026-12-19T19:56:03Z',
    finished_at: '2026-12-19T19:56:05Z',
    records_read: 706,
    records_written: 707,
    error_summary: null,
  },
}

const financial = {
  cycle: {
    id: 'cycle-e2e',
    source_cycle_id: '2',
    cycle_code: cycle.cycle_code,
    status: 'ACTIVO',
    stocking_date: '2026-10-14',
    closing_date: null,
    estimated_harvest_date: '2027-04-14',
  },
  month: '2026-12',
  accumulated: {
    biofloc_direct_cost: '1088187.90',
    accounting_posted_cost: '0',
    accounting_posted_revenue: '0',
    accounting_cost_of_sales: '0',
    accounting_production_cost: '0',
    accounting_operating_expenses: '0',
    accounting_gross_profit: '0',
    accounting_gross_margin_percent: null,
    accounting_net_result: '0',
    accounting_net_margin_percent: null,
    accounting_cost_per_kg_sold: null,
    break_even_revenue: '0',
    harvested_kg: '0',
    sold_kg: '0',
    cost_per_kg: null,
    cost_components: {
      fingerlings: '330000',
      feed: '353636.50',
      biofloc_inputs: '404551.40',
      other_direct: '0',
      tank_unallocated: '0',
    },
    cost_snapshot_at: '2026-12-19T19:56:05Z',
  },
  monthly: {
    biofloc_inventory_consumption: '1088187.90',
    biofloc_issue_movements: 332,
    biofloc_source_expenses: '0',
    biofloc_source_expense_movements: 0,
    accounting_posted_cost: '0',
    accounting_posted_revenue: '0',
    accounting_net_result: '0',
  },
  projected: {
    status: 'NO_BUDGET',
    active_cycle_budget_remaining: '0',
    projected_total_cost_at_harvest: null,
    projection_basis: 'No hay presupuesto activo asignado al ciclo.',
    budgets: [],
    budget_coverage_end: null,
    cycle_closing_date: null,
    estimated_harvest_date: '2027-04-14',
    harvest_target_date: '2027-04-14',
    complete_through_harvest: false,
    note: 'No se proyectan costos futuros sin presupuesto.',
  },
}

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/**', async (route) => {
    const url = route.request().url()
    if (url.includes('/auth/login')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(session) })
      return
    }
    if (url.includes('/cash-accounts')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ currency: 'COP', accounts: [], movements: [], total_balance: '0.00' }) })
      return
    }
    if (url.includes('/reports/income-statement')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ revenue: '0.00', total_costs: '0.00', operating_expenses: '0.00' }) })
      return
    }
    if (url.includes('/financial-documents')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [], outstanding_total: '0.00' }) })
      return
    }
    if (url.includes('/integrations/biofloc/status')) {
      await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(status) })
      return
    }
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify([]) })
  })

  await page.route('**/api/v1/integrations/biofloc/cycles/2/financial**', async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(financial) })
  })
  await page.route('**/api/v1/integrations/biofloc/cycles/2/cost-trace', async route => {
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        cycle_code: cycle.cycle_code,
        cost_components: { fingerling_cost: '330000', feed_cost: '353636.50', biofloc_input_cost: '404551.40', other_direct_cost: '0', tank_cost_unallocated: '0' },
        reconciliation: { source_snapshot_direct_cost: '1088187.90', traced_inventory_issue_cost: '1088187.90', difference: '0', all_issue_movements: 332, unlinked_issue_movements_global: 0, cycle_trace_complete: true },
        harvested_kg: '0', sold_kg: '0', cost_per_kg: null, movement_detail: [],
      }),
    })
  })
  await page.route('**/api/v1/integrations/biofloc/cycles/2/production', async route => {
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        cycle_code: cycle.cycle_code, stocked_fish: 1100, mortality_count: 41, harvested_fish: 0,
        estimated_live_population: 1059, mortality_events: 3,
        latest_biometry: { biometry_id: '14', date: '2026-12-16T17:00:00Z', sample_count: '10', sample_total_g: '1300', average_weight_g: '130' },
        estimated_live_biomass_kg: '137.67', accumulated_direct_cost: '1088187.90',
        estimated_cost_per_live_kg: '7904.32', biomass_status: 'ESTIMATED', source_estimated_months: 6,
        method_note: 'Estimación operativa.',
      }),
    })
  })
  await page.route('**/api/v1/integrations/biofloc/cycles/2/history', async route => {
    await route.fulfill({
      status: 200, contentType: 'application/json',
      body: JSON.stringify({
        feeding_plan_comparison: { basis: 'Referencia', stocked_fish: '1100', reference_stocked_fish: '2570', scale_factor: '0.428', elapsed_weeks_with_feed: 0, latest_feed_date: null, planned_total_20_weeks_kg: '0', weekly: [] },
        production_efficiency_diagnostics: {
          initial_biomass_kg: '1.1', latest_valid_average_weight_g: '130', estimated_live_population: '1059',
          estimated_live_biomass_kg: '137.67', feed_consumed_kg: '0', estimated_mortality_biomass_removed_kg: '0',
          mortality_biomass_estimates: [], estimated_biomass_gain_kg: '136.57', apparent_fca: null,
          average_daily_gain_g: null, elapsed_days_since_stocking: 63, interpretation: 'Indicador de prueba.',
        },
        biometry_history: [], daily_operational_history: [],
        totals: { biometry_records: 12, feeding_events: 0, feed_quantity_kg: '0', feed_cost: '0', biofloc_input_cost: '0', feed_days_with_records: 0, feed_date_span_days: 0, days_without_feed_record: 0 },
        data_quality: { biometry_records_same_day: 0, note: 'Sin alertas.' },
      }),
    })
  })
  await page.route('**/api/v1/integrations/biofloc/inventory', async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [], totals: { purchased_value: '3750000', consumed_value: '1088187.90', on_hand_value: '2661812.10' } }) })
  })
  await page.route('**/api/v1/integrations/biofloc/inventory/kardex**', async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ items: [], checks: { movement_count: 340, unknown_types: 0, unlinked_non_purchase: 0, purchase_receipts: 8 }, limit: 100 }) })
  })
  await page.route('**/api/v1/integrations/biofloc/inventory/valuation', async route => {
    await route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify({ method: 'MOVING_WEIGHTED_AVERAGE', status: 'VALID', items: [], totals: { purchased_value: '3750000', consumed_value: '1088187.90', on_hand_value: '2661812.10' }, issues: [], note: 'Valuación de prueba.' }) })
  })
})

test('cycle financial view uses Biofloc harvest estimate and keeps operational/accounting costs separate', async ({ page }) => {
  await page.goto('/')
  await page.getByLabel('Correo electrónico').fill('owner@example.test')
  await page.getByLabel('Contraseña').fill('correct-password')
  await page.getByRole('button', { name: 'Iniciar sesión' }).click()
  await page.getByRole('button', { name: 'Costos de producción' }).click()

  await expect(page.getByRole('heading', { name: 'Costos de producción' })).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Finanzas del ciclo' })).toBeVisible()
  await expect(page.locator('select option:checked').first()).toHaveText('LT-0000-20261014 · ACTIVO')
  await expect(page.getByText('Fecha objetivo usada para proyección')).toBeVisible()
  await expect(page.getByText('2027-04-14').first()).toBeVisible()
  await expect(page.getByText('Costo operativo acumulado').first()).toBeVisible()
  await expect(page.getByText('Costos contables acumulados').first()).toBeVisible()
})
