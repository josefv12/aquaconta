import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'

const API_URL=import.meta.env.VITE_API_URL||'http://localhost:8000/api/v1'
const money=new Intl.NumberFormat('es-CO',{style:'currency',currency:'COP',maximumFractionDigits:0})
const today=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}
const firstDay=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),'01'].join('-')}
type Period={id:string;year:number;month:number;status:string}
type Account={id:string;code:string;name:string}
type Report=Record<string,any>
type Tab='RESULTS'|'BALANCE'|'CASHFLOW'|'TRIAL'|'LEDGER'
export default function ReportsPage({token}:{token:string}){
 const [tab,setTab]=useState<Tab>('RESULTS'),[start,setStart]=useState(firstDay()),[end,setEnd]=useState(today()),[accountCode,setAccountCode]=useState('1101')
 const [periods,setPeriods]=useState<Period[]>([]),[accounts,setAccounts]=useState<Account[]>([]),[periodId,setPeriodId]=useState('')
 const [results,setResults]=useState<Report|null>(null),[balance,setBalance]=useState<Report|null>(null),[cashflow,setCashflow]=useState<Report|null>(null),[trial,setTrial]=useState<Report|null>(null),[ledger,setLedger]=useState<Report|null>(null)
 const [loading,setLoading]=useState(false),[error,setError]=useState('')
 async function request(path:string){const r=await fetch(API_URL+path,{headers:{Authorization:'Bearer '+token}});const data=await r.json();if(!r.ok)throw new Error(data.detail||'No fue posible consultar el informe.');return data}
 async function loadOptions(){try{const [p,a]=await Promise.all([request('/periods'),request('/accounts')]);setPeriods(p);setAccounts(a);if(p.length)setPeriodId((current:string)=>current||p.find((x:Period)=>x.status!=='CLOSED')?.id||p[0].id);if(a.length)setAccountCode((current:string)=>current||a[0].code)}catch(e){setError(e instanceof Error?e.message:'No fue posible cargar filtros.')}}
 useEffect(()=>{void loadOptions()},[token])
 async function load(){
  if(end<start){setError('La fecha final no puede ser anterior a la inicial.');return}
  setLoading(true);setError('')
  try{
   const [r,b,c]=await Promise.all([
    request('/reports/income-statement?start_date='+start+'&end_date='+end),
    request('/reports/balance-sheet?as_of_date='+end),
    request('/reports/cash-flow?start_date='+start+'&end_date='+end)
   ])
   setResults(r);setBalance(b);setCashflow(c)
   if(periodId)setTrial(await request('/reports/trial-balance?accounting_period_id='+periodId))
   else setTrial(null)
   if(accountCode)setLedger(await request('/reports/general-ledger?account_code='+encodeURIComponent(accountCode)+'&start_date='+start+'&end_date='+end))
   else setLedger(null)
  }catch(e){setError(e instanceof Error?e.message:'Error consultando informes.')}
  finally{setLoading(false)}
 }
 useEffect(()=>{if(periods.length&&accounts.length)void load()},[periodId,accountCode])
 const tabs:[Tab,string][]=[['RESULTS','Estado de resultados'],['BALANCE','Balance general'],['CASHFLOW','Flujo de efectivo'],['TRIAL','Balance de prueba'],['LEDGER','Libro mayor']]
 const amount=(v:any)=>money.format(Number(v||0))
 return <>
  <div className="page-heading"><div><div className="eyebrow">CONTABILIDAD</div><h1>Informes financieros</h1><p>Reportes calculados desde comprobantes contabilizados en AquaConta.</p></div><button className="cash-refresh" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
  {error&&<div className="login-error account-alert">{error}</div>}
  <section className="panel report-filter-panel"><div className="voucher-meta"><label>Desde<input type="date" value={start} onChange={e=>setStart(e.target.value)}/></label><label>Hasta / fecha de corte<input type="date" value={end} onChange={e=>setEnd(e.target.value)}/></label></div><div className="voucher-meta"><label>Periodo para balance de prueba<select value={periodId} onChange={e=>setPeriodId(e.target.value)}><option value="">Seleccionar periodo</option>{periods.map(p=><option key={p.id} value={p.id}>{p.month}/{p.year} · {p.status}</option>)}</select></label><label>Cuenta para libro mayor<select value={accountCode} onChange={e=>setAccountCode(e.target.value)}>{accounts.map(a=><option key={a.id} value={a.code}>{a.code} · {a.name}</option>)}</select></label></div><button className="login-submit" onClick={()=>void load()} disabled={loading}>{loading?'Consultando…':'Consultar informes'}</button></section>
  <div className="report-tabs">{tabs.map(([id,label])=><button key={id} className={tab===id?'selected':''} onClick={()=>setTab(id)}>{label}</button>)}</div>
  {loading&&!results?<div className="table-empty">Calculando informes…</div>:<>
  {tab==='RESULTS'&&results&&<><section className="metric-grid"><Metric title="Ingresos" value={amount(results.revenue)} note="Ingresos contabilizados" tone="green"/><Metric title="Costos de producción y ventas" value={amount(results.total_costs)} note="Costos registrados" tone="orange"/><Metric title="Gastos operativos" value={amount(results.operating_expenses)} note="Gastos del periodo" tone="blue"/><Metric title="Resultado neto" value={amount(results.net_result)} note="Ingresos menos costos y gastos" tone="purple"/></section><ReportTable title="Detalle por cuenta" rows={results.accounts||[]} columns={['code','name','account_type','amount']} labels={['Código','Cuenta','Tipo','Valor']} moneyColumns={['amount']}/></>}
  {tab==='BALANCE'&&balance&&<><section className="metric-grid"><Metric title="Activos" value={amount(balance.total_assets)} note="Saldo a la fecha de corte" tone="green"/><Metric title="Pasivos" value={amount(balance.total_liabilities)} note="Obligaciones reconocidas" tone="orange"/><Metric title="Patrimonio" value={amount(balance.total_equity)} note="Incluye resultado del año" tone="blue"/><Metric title="Ecuación contable" value={balance.is_balanced?'Cuadrada':'Revisar'} note={'Diferencia: '+amount(balance.accounting_equation_difference)} tone="purple"/></section>{[['Activos',balance.assets],['Pasivos',balance.liabilities],['Patrimonio',balance.equity]].map(([title,rows]:any)=><ReportTable key={title} title={title} rows={rows||[]} columns={['code','name','balance']} labels={['Código','Cuenta','Saldo']} moneyColumns={['balance']}/>)}</>}
  {tab==='CASHFLOW'&&cashflow&&<><section className="metric-grid"><Metric title="Operación" value={amount(cashflow.operating_cash_flow)} note="Flujo operativo" tone="green"/><Metric title="Inversión" value={amount(cashflow.investing_cash_flow)} note="Flujo de inversión" tone="blue"/><Metric title="Financiación" value={amount(cashflow.financing_cash_flow)} note="Flujo de financiación" tone="orange"/><Metric title="Cambio neto de efectivo" value={amount(cashflow.net_change_in_cash)} note="Variación del periodo" tone="purple"/></section><p className="cash-note">{cashflow.note}</p><ReportTable title="Movimientos clasificados" rows={cashflow.movements||[]} columns={['date','voucher_number','description','cash_inflow','cash_outflow']} labels={['Fecha','Comprobante','Descripción','Entradas','Salidas']} moneyColumns={['cash_inflow','cash_outflow']}/></>}
  {tab==='TRIAL'&&trial&&<><section className="metric-grid"><Metric title="Total débitos" value={amount(trial.total_debit)} note="Periodo seleccionado" tone="blue"/><Metric title="Total créditos" value={amount(trial.total_credit)} note="Periodo seleccionado" tone="green"/><Metric title="Diferencia" value={amount(trial.difference)} note={trial.is_balanced?'Balance cuadrado':'Requiere revisión'} tone="orange"/></section><ReportTable title="Balance de prueba" rows={trial.accounts||[]} columns={['code','name','debit','credit','balance']} labels={['Código','Cuenta','Débito','Crédito','Saldo']} moneyColumns={['debit','credit','balance']}/></>}
  {tab==='LEDGER'&&ledger&&<><section className="panel"><div className="panel-heading"><div><h2>{ledger.account?.code} · {ledger.account?.name}</h2><p>Saldo inicial: {amount(ledger.opening_balance)} · Saldo final: {amount(ledger.closing_balance)}</p></div></div></section><ReportTable title="Movimientos del mayor" rows={ledger.movements||[]} columns={['date','voucher_number','description','debit','credit','running_balance']} labels={['Fecha','Comprobante','Descripción','Débito','Crédito','Saldo acumulado']} moneyColumns={['debit','credit','running_balance']}/></>}
  </>}
 </>
}
function Metric({title,value,note,tone}:{title:string;value:string;note:string;tone:string}){return <div className={'metric-card report-metric '+tone}><div className="metric-top"><span>{title}</span></div><strong>{value}</strong><small>{note}</small></div>}
function ReportTable({title,rows,columns,labels,moneyColumns=[]}:{title:string;rows:any[];columns:string[];labels:string[];moneyColumns?:string[]}){return <section className="panel report-table-panel"><div className="panel-heading"><div><h2>{title}</h2><p>{rows.length} registros</p></div></div>{!rows.length?<div className="table-empty">No hay movimientos para los filtros seleccionados.</div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr>{labels.map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={row.account_id||row.entry_id||row.voucher_number||i}>{columns.map(col=><td key={col}>{moneyColumns.includes(col)?money.format(Number(row[col]||0)):String(row[col]??'—')}</td>)}</tr>)}</tbody></table></div>}</section>}
