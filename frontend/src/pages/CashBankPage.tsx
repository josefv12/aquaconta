import { useEffect, useMemo, useState } from 'react'
import { ArrowDownLeft, ArrowUpRight, RefreshCw, Wallet } from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })
const dateFormat = new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium' })

type CashAccount = { id: string; code: string; name: string; balance: string }
type Movement = {
  id: string; date: string; voucher_number: number; voucher_type: string
  description: string; memo: string | null; account_code: string; account_name: string
  debit: string; credit: string; amount: string
}
type CashData = { currency: string; accounts: CashAccount[]; movements: Movement[]; total_balance: string }

export default function CashBankPage({ token, onOpenVouchers }: { token: string; onOpenVouchers: () => void }) {
  const [data, setData] = useState<CashData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true); setError('')
    try {
      const response = await fetch(API_URL + '/cash-accounts', { headers: { Authorization: 'Bearer ' + token } })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail || 'No se pudieron consultar los saldos de caja y bancos.')
      setData(result as CashData)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error de conexión con AquaConta.')
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { void load() }, [token])

  const totalDebits = useMemo(() => (data?.movements || []).reduce((sum, row) => sum + Number(row.debit), 0), [data])
  const totalCredits = useMemo(() => (data?.movements || []).reduce((sum, row) => sum + Number(row.credit), 0), [data])

  return <>
    <div className="page-heading">
      <div><div className="eyebrow">FINANZAS</div><h1>Caja y bancos</h1><p>Saldos y movimientos contabilizados en las cuentas de efectivo.</p></div>
      <button className="cash-refresh" onClick={() => void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button>
    </div>
    {error && <div className="login-error account-alert">{error}</div>}
    <section className="cash-account-grid">
      <div className="cash-total-card"><div className="cash-card-label"><Wallet size={16}/> Saldo total disponible</div><strong>{loading ? 'Cargando…' : money.format(Number(data?.total_balance || 0))}</strong><small>Saldo según comprobantes contabilizados</small></div>
      {(data?.accounts || []).map(account => <div className="cash-account-card" key={account.id}><span>{account.code} · {account.name}</span><strong>{money.format(Number(account.balance))}</strong><small>Saldo contable actual</small></div>)}
    </section>
    <section className="cash-summary-strip">
      <div><span>Débitos registrados · últimos 250 movimientos</span><b>{money.format(totalDebits)}</b></div>
      <div><span>Créditos registrados · últimos 250 movimientos</span><b>{money.format(totalCredits)}</b></div>
    </section>
    <section className="panel cash-movements-panel">
      <div className="panel-heading"><div><h2>Movimientos recientes</h2><p>Solo comprobantes contabilizados; los borradores no afectan los saldos.</p></div><span className="muted-tag">{data?.movements.length || 0} registros</span></div>
      {loading ? <div className="table-empty">Consultando movimientos…</div> : !data?.movements.length ? <div className="table-empty">Todavía no hay movimientos contabilizados en caja o bancos.</div> :
        <div className="accounts-table-wrap"><table className="accounts-table cash-movements-table"><thead><tr><th>Fecha</th><th>Comprobante</th><th>Cuenta</th><th>Descripción</th><th>Débito</th><th>Crédito</th><th>Impacto neto</th></tr></thead><tbody>
          {data.movements.map(row => <tr key={row.id}><td>{dateFormat.format(new Date(row.date + 'T12:00:00'))}</td><td>#{row.voucher_number}</td><td>{row.account_name}</td><td>{row.memo || row.description}</td><td>{Number(row.debit) ? money.format(Number(row.debit)) : '—'}</td><td>{Number(row.credit) ? money.format(Number(row.credit)) : '—'}</td><td className={Number(row.amount) >= 0 ? 'cash-positive' : 'cash-negative'}>{money.format(Number(row.amount))}</td></tr>)}
        </tbody></table></div>}
      <div className="cash-footer"><span><ArrowDownLeft size={14}/> Débito aumenta caja/bancos</span><span><ArrowUpRight size={14}/> Crédito disminuye caja/bancos</span></div>
    </section>
    <div className="cash-note">Para registrar un ingreso, egreso o traslado, crea el comprobante contable correspondiente. Esta pantalla consulta el mayor contable y no crea movimientos duplicados.</div>
    <button className="login-submit cash-create-voucher" onClick={onOpenVouchers}>Ir a comprobantes</button>
  </>
}
