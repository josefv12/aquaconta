import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { ArrowDownLeft, ArrowUpRight, RefreshCw, Wallet } from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })
const dateFormat = new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium' })
const today = () => { const d = new Date(); return [d.getFullYear(), String(d.getMonth()+1).padStart(2,'0'), String(d.getDate()).padStart(2,'0')].join('-') }

type CashAccount = { id: string; code: string; name: string; balance: string }
type Movement = {
  id: string; date: string; voucher_number: number; voucher_type: string
  description: string; memo: string | null; account_code: string; account_name: string
  debit: string; credit: string; amount: string
}
type CashData = { currency: string; accounts: CashAccount[]; movements: Movement[]; total_balance: string }
type Account = { id: string; code: string; name: string; is_postable: boolean; is_active: boolean }
type Period = { id: string; year: number; month: number; status: string }
type ThirdParty = { id: string; party_type: string; display_name: string; document_number: string | null }
type Operation = 'RECEIPT' | 'PAYMENT' | 'TRANSFER'
type Draft = { id: string; voucher_number: number; description: string; debit_total: string; credit_total: string }

export default function CashBankPage({ token, onOpenVouchers }: { token: string; onOpenVouchers: () => void }) {
  const [data, setData] = useState<CashData | null>(null)
  const [accounts, setAccounts] = useState<Account[]>([])
  const [periods, setPeriods] = useState<Period[]>([])
  const [thirdParties, setThirdParties] = useState<ThirdParty[]>([])
  const [thirdPartyId, setThirdPartyId] = useState('')
  const [externalReference, setExternalReference] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [operation, setOperation] = useState<Operation>('RECEIPT')
  const [cashAccountId, setCashAccountId] = useState('')
  const [destinationAccountId, setDestinationAccountId] = useState('')
  const [counterpartId, setCounterpartId] = useState('')
  const [periodId, setPeriodId] = useState('')
  const [entryDate, setEntryDate] = useState(today())
  const [amount, setAmount] = useState('')
  const [description, setDescription] = useState('')
  const [draft, setDraft] = useState<Draft | null>(null)

  async function request(path: string, options: RequestInit = {}) {
    const headers = new Headers(options.headers)
    headers.set('Authorization', 'Bearer ' + token)
    const response = await fetch(API_URL + path, { ...options, headers })
    const result = await response.json()
    if (!response.ok) throw new Error(result.detail || 'No se pudo completar la operación.')
    return result
  }

  async function load() {
    setLoading(true); setError('')
    try {
      const [cash, chart, accountingPeriods, parties] = await Promise.all([
        request('/cash-accounts'), request('/accounts'), request('/periods'), request('/third-parties'),
      ])
      setData(cash as CashData)
      setAccounts(chart as Account[])
      setPeriods(accountingPeriods as Period[])
      setThirdParties(parties as ThirdParty[])
      const cashAccounts = (cash as CashData).accounts
      if (!cashAccountId && cashAccounts.length) setCashAccountId(cashAccounts[0].id)
      const open = (accountingPeriods as Period[]).find(p => p.status === 'OPEN' || p.status === 'REOPENED')
      if (open && !periodId) setPeriodId(open.id)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error de conexión con AquaConta.')
    } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [token])

  const cashAccounts = data?.accounts || []
  const availableAccounts = accounts.filter(a => a.is_postable && a.is_active)
  const counterpartAccounts = availableAccounts.filter(a => !['1101', '1102'].includes(a.code))
  const openPeriods = periods.filter(p => p.status === 'OPEN' || p.status === 'REOPENED')
  const totalDebits = useMemo(() => (data?.movements || []).reduce((sum, row) => sum + Number(row.debit), 0), [data])
  const totalCredits = useMemo(() => (data?.movements || []).reduce((sum, row) => sum + Number(row.credit), 0), [data])

  function resetForm() {
    setAmount(''); setDescription(''); setDraft(null); setEntryDate(today()); setThirdPartyId(''); setExternalReference('')
  }

  async function createMovement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setError(''); setNotice('')
    try {
      const value = Number(amount)
      if (!Number.isFinite(value) || value <= 0 || Math.round(value * 100) !== value * 100) throw new Error('Ingresa un valor mayor que cero con máximo dos decimales.')
      if (operation === 'TRANSFER' && (!destinationAccountId || destinationAccountId === cashAccountId)) throw new Error('Selecciona una cuenta destino diferente de la cuenta origen.')
      const cashLine = { account_id: cashAccountId, debit: operation === 'RECEIPT' ? amount : '0.00', credit: operation === 'RECEIPT' ? '0.00' : amount, memo: null }
      const counterpartLine = operation === 'TRANSFER'
        ? { account_id: destinationAccountId, debit: amount, credit: '0.00', memo: null }
        : { account_id: counterpartId, debit: operation === 'PAYMENT' ? amount : '0.00', credit: operation === 'PAYMENT' ? '0.00' : amount, memo: null }
      const lines = operation === 'TRANSFER'
        ? [counterpartLine, { ...cashLine, debit: '0.00', credit: amount }]
        : operation === 'RECEIPT' ? [cashLine, counterpartLine] : [counterpartLine, cashLine]
      const result = await request('/vouchers', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voucher_type: operation, accounting_period_id: periodId, entry_date: entryDate, description: description.trim(), third_party_id: thirdPartyId || null, external_reference: externalReference.trim() || null, lines }),
      }) as Draft
      setDraft(result)
      setNotice('Borrador creado. Revisa la operación y contabilízala para actualizar los saldos.')
    } catch (err) { setError(err instanceof Error ? err.message : 'No se pudo crear el borrador.') }
    finally { setSaving(false) }
  }

  async function postMovement() {
    if (!draft) return
    setSaving(true); setError(''); setNotice('')
    try {
      await request('/vouchers/' + draft.id + '/post', { method: 'POST' })
      setNotice('Movimiento contabilizado. Los saldos y los informes se actualizarán desde el mayor contable.')
      setDraft(null); setAmount(''); setDescription('')
      await load()
    } catch (err) { setError(err instanceof Error ? err.message : 'No se pudo contabilizar el movimiento.') }
    finally { setSaving(false) }
  }

  return <>
    <div className="page-heading">
      <div><div className="eyebrow">FINANZAS</div><h1>Caja y bancos</h1><p>Saldos y movimientos contabilizados en las cuentas de efectivo.</p></div>
      <button className="cash-refresh" onClick={() => void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button>
    </div>
    {error && <div className="login-error account-alert">{error}</div>}
    {notice && <div className="notice">{notice}</div>}
    <section className="cash-account-grid">
      <div className="cash-total-card"><div className="cash-card-label"><Wallet size={16}/> Saldo total disponible</div><strong>{loading ? 'Cargando…' : money.format(Number(data?.total_balance || 0))}</strong><small>Saldo según comprobantes contabilizados</small></div>
      {cashAccounts.map(account => <div className="cash-account-card" key={account.id}><span>{account.code} · {account.name}</span><strong>{money.format(Number(account.balance))}</strong><small>Saldo contable actual</small></div>)}
    </section>
    <section className="cash-summary-strip">
      <div><span>Débitos registrados · últimos 250 movimientos</span><b>{money.format(totalDebits)}</b></div>
      <div><span>Créditos registrados · últimos 250 movimientos</span><b>{money.format(totalCredits)}</b></div>
    </section>

    <section className="panel voucher-form-panel">
      <div className="panel-heading"><div><h2>Registrar movimiento</h2><p>El sistema genera las dos líneas contables de la operación.</p></div><span className="muted-tag">Partida doble</span></div>
      <form className="voucher-form" onSubmit={createMovement}>
        <div className="voucher-meta">
          <label>Tipo de movimiento<select value={operation} onChange={e => { setOperation(e.target.value as Operation); setDraft(null) }} disabled={!!draft}><option value="RECEIPT">Ingreso</option><option value="PAYMENT">Egreso</option><option value="TRANSFER">Traslado entre cuentas</option></select></label>
          <label>Fecha<input type="date" value={entryDate} onChange={e => setEntryDate(e.target.value)} required disabled={!!draft}/></label>
        </div>
        <div className="voucher-meta">
          <label>{operation === 'TRANSFER' ? 'Cuenta origen' : 'Caja o banco'}<select value={cashAccountId} onChange={e => setCashAccountId(e.target.value)} required disabled={!!draft}><option value="">Selecciona caja o banco</option>{cashAccounts.map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>
          {operation === 'TRANSFER'
            ? <label>Cuenta destino<select value={destinationAccountId} onChange={e => setDestinationAccountId(e.target.value)} required disabled={!!draft}><option value="">Selecciona destino</option>{cashAccounts.filter(a => a.id !== cashAccountId).map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>
            : <label>Cuenta de contrapartida<select value={counterpartId} onChange={e => setCounterpartId(e.target.value)} required disabled={!!draft}><option value="">Selecciona categoría contable</option>{counterpartAccounts.map(a => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label>}
        </div>
        <div className="voucher-meta">
          <label>Periodo contable<select value={periodId} onChange={e => setPeriodId(e.target.value)} required disabled={!!draft}><option value="">Selecciona periodo abierto</option>{openPeriods.map(p => <option key={p.id} value={p.id}>{p.month}/{p.year}</option>)}</select></label>
          <label>Valor (COP)<input type="number" min="0.01" step="0.01" value={amount} onChange={e => setAmount(e.target.value)} placeholder="0.00" required disabled={!!draft}/></label>
        </div>
        <div className="voucher-meta"><label>Tercero (opcional)<select value={thirdPartyId} onChange={e => setThirdPartyId(e.target.value)} disabled={!!draft}><option value="">Sin tercero asociado</option>{thirdParties.map(p => <option key={p.id} value={p.id}>{p.display_name}{p.document_number ? ' · ' + p.document_number : ''}</option>)}</select></label><label>Referencia externa<input value={externalReference} onChange={e => setExternalReference(e.target.value)} placeholder="Factura, recibo, referencia" maxLength={120} disabled={!!draft}/></label></div>
        <label>Descripción<input value={description} onChange={e => setDescription(e.target.value)} placeholder="Ej. Venta de tilapia / compra de alimento" minLength={3} maxLength={1000} required disabled={!!draft}/></label>
        {!draft ? <button className="login-submit voucher-submit" disabled={saving || !periodId || !cashAccountId || !amount || !description.trim() || (operation !== 'TRANSFER' && !counterpartId) || (operation === 'TRANSFER' && !destinationAccountId)}>{saving ? 'Guardando…' : 'Crear borrador'}</button> :
          <div className="voucher-totals"><div><span>Borrador #{draft.voucher_number}</span><b>{money.format(Number(draft.debit_total))}</b></div><div><span>Débitos y créditos balanceados</span><b>{money.format(Number(draft.credit_total))}</b></div><button type="button" className="login-submit voucher-submit" disabled={saving} onClick={() => void postMovement()}>{saving ? 'Contabilizando…' : 'Confirmar y contabilizar'}</button><button type="button" className="text-button" disabled={saving} onClick={resetForm}>Cancelar borrador (conservar en comprobantes)</button></div>}
      </form>
      <p className="cash-note">Cada movimiento se guarda como comprobante. Ingresos: débito a caja/banco; egresos: crédito a caja/banco; traslados: débito a destino y crédito a origen. El tercero y la referencia externa se guardan en el comprobante. La carga del archivo soporte está en preparación.</p>
    </section>

    <section className="panel cash-movements-panel">
      <div className="panel-heading"><div><h2>Movimientos recientes</h2><p>Solo comprobantes contabilizados; los borradores no afectan los saldos.</p></div><span className="muted-tag">{data?.movements.length || 0} registros</span></div>
      {loading ? <div className="table-empty">Consultando movimientos…</div> : !data?.movements.length ? <div className="table-empty">Todavía no hay movimientos contabilizados en caja o bancos.</div> :
        <div className="accounts-table-wrap"><table className="accounts-table cash-movements-table"><thead><tr><th>Fecha</th><th>Comprobante</th><th>Cuenta</th><th>Descripción</th><th>Débito</th><th>Crédito</th><th>Impacto neto</th></tr></thead><tbody>
          {data.movements.map(row => <tr key={row.id}><td>{dateFormat.format(new Date(row.date + 'T12:00:00'))}</td><td>#{row.voucher_number}</td><td>{row.account_name}</td><td>{row.memo || row.description}</td><td>{Number(row.debit) ? money.format(Number(row.debit)) : '—'}</td><td>{Number(row.credit) ? money.format(Number(row.credit)) : '—'}</td><td className={Number(row.amount) >= 0 ? 'cash-positive' : 'cash-negative'}>{money.format(Number(row.amount))}</td></tr>)}
        </tbody></table></div>}
      <div className="cash-footer"><span><ArrowDownLeft size={14}/> Débito aumenta caja/bancos</span><span><ArrowUpRight size={14}/> Crédito disminuye caja/bancos</span></div>
    </section>
    <button className="login-submit cash-create-voucher" onClick={onOpenVouchers}>Ir a comprobantes</button>
  </>
}
