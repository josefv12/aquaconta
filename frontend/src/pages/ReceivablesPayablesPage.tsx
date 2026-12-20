import { useEffect, useState } from 'react'
import { RefreshCw, ArrowDownLeft, ArrowUpRight } from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })
const dateFormat = new Intl.DateTimeFormat('es-CO', { dateStyle: 'medium' })

type BalanceItem = {
  third_party_id: string
  display_name: string
  party_type: string
  document_type: string | null
  document_number: string | null
  debit_total: string
  credit_total: string
  balance: string
  balance_nature: 'NORMAL' | 'ANTICIPATED_OR_CREDIT'
  last_activity: string | null
}
type BalanceResponse = {
  kind: 'RECEIVABLE' | 'PAYABLE'
  account_code: string
  currency: string
  items: BalanceItem[]
  count: number
  total_balance: string
  method: string
}

export default function ReceivablesPayablesPage({ token, kind }: { token: string; kind: 'RECEIVABLE' | 'PAYABLE' }) {
  const [data, setData] = useState<BalanceResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  async function load() {
    setLoading(true); setError('')
    try {
      const response = await fetch(`${API_URL}/balances/third-parties?kind=${kind}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'No fue posible consultar los saldos.')
      setData(body as BalanceResponse)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Error de conexión con AquaConta.')
    } finally { setLoading(false) }
  }
  useEffect(() => { void load() }, [token, kind])

  const title = kind === 'RECEIVABLE' ? 'Cuentas por cobrar' : 'Cuentas por pagar'
  const subtitle = kind === 'RECEIVABLE'
    ? 'Saldos pendientes de clientes según el mayor contable.'
    : 'Obligaciones pendientes con proveedores según el mayor contable.'

  return <>
    <div className="page-heading">
      <div><div className="eyebrow">FINANZAS · CARTERA</div><h1>{title}</h1><p>{subtitle}</p></div>
      <button className="cash-refresh" onClick={() => void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button>
    </div>
    {error && <div className="login-error account-alert">{error}</div>}
    <section className="cash-account-grid">
      <div className="cash-total-card">
        <div className="cash-card-label">{kind === 'RECEIVABLE' ? <ArrowDownLeft size={16}/> : <ArrowUpRight size={16}/>} Saldo neto total</div>
        <strong>{loading ? 'Cargando…' : money.format(Number(data?.total_balance || 0))}</strong>
        <small>Cuenta contable {data?.account_code || (kind === 'RECEIVABLE' ? '1201' : '2101')}</small>
      </div>
      <div className="cash-account-card"><span>Terceros con saldo</span><strong>{loading ? '—' : data?.count ?? 0}</strong><small>Solo comprobantes contabilizados</small></div>
    </section>
    <section className="panel third-party-list-panel">
      <div className="panel-heading"><div><h2>Detalle por tercero</h2><p>Saldo neto acumulado por cliente o proveedor.</p></div></div>
      {loading ? <div className="table-empty">Consultando el mayor contable…</div> : !data?.items.length ? <div className="table-empty">No hay saldos pendientes registrados para este módulo.</div> :
        <div className="accounts-table-wrap"><table className="accounts-table third-party-table"><thead><tr><th>Tercero</th><th>Documento</th><th>Última actividad</th><th>Naturaleza</th><th>Saldo</th></tr></thead><tbody>
          {data.items.map(item => <tr key={item.third_party_id}>
            <td><b>{item.display_name}</b><div className="cash-note">{item.party_type === 'CUSTOMER' ? 'Cliente' : item.party_type === 'SUPPLIER' ? 'Proveedor' : item.party_type}</div></td>
            <td>{item.document_type || '—'} {item.document_number || ''}</td>
            <td>{item.last_activity ? dateFormat.format(new Date(item.last_activity + 'T12:00:00')) : '—'}</td>
            <td>{item.balance_nature === 'NORMAL' ? 'Saldo pendiente' : 'Saldo a favor / anticipo'}</td>
            <td><b>{money.format(Math.abs(Number(item.balance)))}</b></td>
          </tr>)}
        </tbody></table></div>}
      <p className="cash-note">{data?.method || 'Los saldos se calculan desde el libro mayor y no modifican la contabilidad.'}</p>
    </section>
  </>
}
