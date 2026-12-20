import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })
type Account = { id: string; code: string; name: string; account_type: string; is_active: boolean; is_postable: boolean }
type Period = { id: string; year: number; month: number; status: string }
type Cycle = { id: string; source_cycle_id: string; cycle_code: string; status: string }
type ThirdParty = { id: string; display_name: string; is_active: boolean }
type ExpenseLine = { account_id: string; production_cycle_id: string; amount: string; memo: string }
type PostedLine = { account_id: string; production_cycle_id: string | null; debit: string; credit: string; memo: string | null }
type Voucher = { id: string; voucher_number: number; voucher_type: string; description: string; status: string; entry_date: string; debit_total: string; lines: PostedLine[] }
const today = () => new Date().toLocaleDateString('en-CA')
const monthName = (month: number) => ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'][month - 1] || String(month)
const blankLine = (): ExpenseLine => ({ account_id: '', production_cycle_id: '', amount: '', memo: '' })
const toCents = (value: string) => {
  const normalized = value.trim()
  if (!/^\\d+(\\.\\d{1,2})?$/.test(normalized)) return 0
  const [whole, fraction = ''] = normalized.split('.')
  return Number(whole) * 100 + Number((fraction + '00').slice(0, 2))
}
const centsToDecimal = (cents: number) => Math.floor(cents / 100) + '.' + String(cents % 100).padStart(2, '0')

export default function ManualExpensesPage({ token }: { token: string }) {
  const [accounts, setAccounts] = useState<Account[]>([])
  const [periods, setPeriods] = useState<Period[]>([])
  const [cycles, setCycles] = useState<Cycle[]>([])
  const [thirdParties, setThirdParties] = useState<ThirdParty[]>([])
  const [vouchers, setVouchers] = useState<Voucher[]>([])
  const [periodId, setPeriodId] = useState('')
  const [entryDate, setEntryDate] = useState(today())
  const [description, setDescription] = useState('')
  const [cashAccountId, setCashAccountId] = useState('')
  const [thirdPartyId, setThirdPartyId] = useState('')
  const [lines, setLines] = useState<ExpenseLine[]>([blankLine()])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const openPeriods = periods.filter(p => p.status === 'OPEN' || p.status === 'REOPENED')
  const costAccounts = accounts.filter(a => a.is_active && a.is_postable && (a.account_type === 'EXPENSE' || a.account_type === 'PRODUCTION_COST'))
  const cashAccounts = accounts.filter(a => a.is_active && a.is_postable && ['1101', '1102'].includes(a.code))
  const totalCents = lines.reduce((sum, line) => sum + toCents(line.amount), 0)
  const total = totalCents / 100
  const cycleNames = useMemo(() => new Map<string, string>(cycles.map(c => [c.id, c.cycle_code] as [string, string])), [cycles])
  const costAccountIds = useMemo(() => new Set(costAccounts.map(a => a.id)), [costAccounts])
  const recentExpenses = vouchers.filter(v => v.lines.some(line => Number(line.debit) > 0 && costAccountIds.has(line.account_id))).slice(0, 20)

  async function request(path: string, options: RequestInit = {}) {
    const headers = new Headers(options.headers)
    headers.set('Authorization', 'Bearer ' + token)
    const response = await fetch(API_URL + path, { ...options, headers })
    const body = await response.json()
    if (!response.ok) throw new Error(body.detail || 'No fue posible completar la operación.')
    return body
  }

  async function load() {
    setLoading(true)
    setError('')
    try {
      const [a, p, c, t, v] = await Promise.all([
        request('/accounts'), request('/periods'),
        request('/integrations/biofloc/status'), request('/third-parties'),
        request('/vouchers')
      ])
      setAccounts(a as Account[])
      setPeriods(p as Period[])
      setCycles(((c.cycles || []) as Cycle[]).filter(x => String(x.status || '').trim().toUpperCase() === 'ACTIVO'))
      setThirdParties((t as ThirdParty[]).filter(x => x.is_active))
      setVouchers(v as Voucher[])
      const activePeriods = (p as Period[]).filter(x => x.status === 'OPEN' || x.status === 'REOPENED')
      const current = activePeriods.find(x => x.year === new Date().getFullYear() && x.month === new Date().getMonth() + 1) || activePeriods[0]
      if (current) setPeriodId(old => old && activePeriods.some(x => x.id === old) ? old : current.id)
      const cash = (a as Account[]).filter(x => x.is_active && x.is_postable && ['1101','1102'].includes(x.code))
      if (cash.length) setCashAccountId(old => old && cash.some(x => x.id === old) ? old : cash[0].id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error de conexión.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void load() }, [token])

  function updateLine(index: number, key: keyof ExpenseLine, value: string) {
    setLines(current => current.map((line, i) => i === index ? { ...line, [key]: value } : line))
  }

  async function createExpense(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setError('')
    setNotice('')
    try {
      if (!periodId || !cashAccountId) throw new Error('Selecciona un período abierto y una cuenta de caja o bancos.')
      if (!lines.length || lines.some(line => !line.account_id || !(toCents(line.amount) > 0))) throw new Error('Cada detalle debe tener una cuenta de gasto/costo y un valor mayor que cero.')
      const debitLines = lines.map(line => ({
        account_id: line.account_id,
        production_cycle_id: line.production_cycle_id || null,
        debit: centsToDecimal(toCents(line.amount)),
        credit: '0.00',
        memo: line.memo.trim() || null
      }))
      const payload = {
        voucher_type: 'PAYMENT',
        third_party_id: thirdPartyId || null,
        accounting_period_id: periodId,
        entry_date: entryDate,
        description: description.trim(),
        lines: [...debitLines, { account_id: cashAccountId, production_cycle_id: null, debit: '0.00', credit: centsToDecimal(totalCents), memo: 'Salida de caja/bancos por gasto' }]
      }
      const result = await request('/vouchers', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
      setNotice('Gasto registrado como comprobante en borrador #' + result.voucher_number + '. Revísalo y contabilízalo en Comprobantes.')
      setDescription('')
      setThirdPartyId('')
      setLines([blankLine()])
      await load()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No fue posible registrar el gasto.')
    } finally {
      setSaving(false)
    }
  }

  return <>
    <div className="page-heading">
      <div><div className="eyebrow">FINANZAS · REGISTRO CONTABLE</div><h1>Gastos</h1><p>Registra gastos pagados y distribuye sus costos entre ciclos activos.</p></div>
      <button type="button" className="text-button" onClick={() => void load()} disabled={loading || saving}>Actualizar ↻</button>
    </div>
    {error && <div className="login-error account-alert">{error}</div>}
    {notice && <div className="notice">{notice}</div>}
    <section className="panel">
      <div className="panel-heading"><div><h2>Nuevo gasto pagado</h2><p>Se crea un comprobante en borrador con partida doble; no se contabiliza automáticamente.</p></div></div>
      {loading ? <div className="table-empty">Cargando cuentas, períodos y ciclos…</div> : <>
        <form className="voucher-form" onSubmit={createExpense}>
          <div className="voucher-meta">
            <label>Período contable<select required value={periodId} onChange={e => setPeriodId(e.target.value)}><option value="">Selecciona período abierto</option>{openPeriods.map(p => <option key={p.id} value={p.id}>{monthName(p.month)} {p.year}</option>)}</select></label>
            <label>Fecha<input type="date" required value={entryDate} onChange={e => setEntryDate(e.target.value)} /></label>
          </div>
          <div className="voucher-meta">
            <label>Pagado desde<select required value={cashAccountId} onChange={e => setCashAccountId(e.target.value)}><option value="">Selecciona caja o banco</option>{cashAccounts.map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>
            <label>Proveedor / tercero (opcional)<select value={thirdPartyId} onChange={e => setThirdPartyId(e.target.value)}><option value="">Sin tercero</option>{thirdParties.map(p => <option key={p.id} value={p.id}>{p.display_name}</option>)}</select></label>
          </div>
          <label>Concepto<input required minLength={3} maxLength={1000} value={description} onChange={e => setDescription(e.target.value)} placeholder="Ej. Energía del sistema de aireación" /></label>
          <div className="voucher-lines-head"><b>Distribución del gasto</b><span>{lines.length} detalle(s)</span></div>
          <div className="voucher-line-labels"><span>Cuenta de gasto/costo</span><span>Ciclo destino</span><span>Valor (COP)</span><span></span></div>
          {lines.map((line, index) => <div className="voucher-line" key={index}>
            <select required value={line.account_id} onChange={e => updateLine(index, 'account_id', e.target.value)}><option value="">Cuenta</option>{costAccounts.map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select>
            <select value={line.production_cycle_id} onChange={e => updateLine(index, 'production_cycle_id', e.target.value)}><option value="">General / sin ciclo</option>{cycles.map(c => <option key={c.id} value={c.id}>{c.cycle_code}</option>)}</select>
            <input type="number" min="0.01" step="0.01" required value={line.amount} onChange={e => updateLine(index, 'amount', e.target.value)} placeholder="0.00" />
            <button type="button" className="remove-line" title="Eliminar detalle" disabled={lines.length <= 1} onClick={() => setLines(current => current.filter((_, i) => i !== index))}>×</button>
          </div>)}
          <button type="button" className="add-line" onClick={() => setLines(current => [...current, blankLine()])}>+ Agregar ciclo / detalle</button>
          <div className="voucher-totals"><div><span>Total gasto</span><b>{money.format(total)}</b></div><div><span>Contrapartida</span><b>{money.format(total)}</b></div><div className={total > 0 ? 'balanced' : 'unbalanced'}><span>Estado</span><b>{total > 0 ? 'Listo para guardar' : 'Ingresa valores'}</b></div></div>
          <button className="login-submit voucher-submit" disabled={saving || !periodId || !cashAccountId || !costAccounts.length || total <= 0}>{saving ? 'Guardando…' : 'Guardar gasto en borrador'}</button>
        </form>
        <p className="muted-tag">Cada detalle puede asignarse a un ciclo activo. Para repartir un gasto general entre varios ciclos, agrega una línea por ciclo y distribuye el valor total. Los gastos sin ciclo quedan como generales. Los gastos pendientes de pago se registran en Cuentas por pagar.</p>
      </>}
    </section>
    <section className="panel voucher-list-panel">
      <div className="panel-heading"><div><h2>Historial de gastos</h2><p>Movimientos registrados en el libro contable.</p></div></div>
      {loading ? <div className="table-empty">Cargando historial…</div> : recentExpenses.length === 0 ? <div className="table-empty">Todavía no hay gastos contables registrados.</div> :
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Fecha</th><th>Comprobante</th><th>Concepto</th><th>Detalle por ciclo</th><th>Valor</th><th>Estado</th></tr></thead><tbody>
          {recentExpenses.map(v => {
            const costLines = v.lines.filter(line => Number(line.debit) > 0 && costAccountIds.has(line.account_id))
            return <tr key={v.id}><td>{v.entry_date}</td><td>#{v.voucher_number}</td><td>{v.description}</td><td>{costLines.map((line, i) => <div key={i}>{cycleNames.get(line.production_cycle_id || '') || 'General'} · {money.format(Number(line.debit))}</div>)}</td><td>{money.format(costLines.reduce((sum, line) => sum + Number(line.debit), 0))}</td><td>{v.status === 'POSTED' ? 'Contabilizado' : v.status === 'REVERSED' ? 'Revertido' : 'Borrador'}</td></tr>
          })}
        </tbody></table></div>}
    </section>
  </>
}
