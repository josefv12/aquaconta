import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'

const API_URL=import.meta.env.VITE_API_URL||'http://localhost:8000/api/v1'
const money=new Intl.NumberFormat('es-CO',{style:'currency',currency:'COP',maximumFractionDigits:0})
const today=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')}
const firstDay=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),'01'].join('-')}
type Period={id:string;year:number;month:number;status:string}
type Account={id:string;code:string;name:string}
type Report=Record<string,any>
type CloseReadiness={year:number;ready:boolean;annual_result_before_close:string;blockers:string[];periods_found:number;missing_months:number[];non_closed_months:number[]}
type Tab='RESULTS'|'BALANCE'|'CASHFLOW'|'TRIAL'|'LEDGER'|'INDICATORS'
export default function ReportsPage({token,role}:{token:string;role:string}){
 const [tab,setTab]=useState<Tab>('RESULTS'),[start,setStart]=useState(firstDay()),[end,setEnd]=useState(today()),[accountCode,setAccountCode]=useState('1101')
 const [periods,setPeriods]=useState<Period[]>([]),[accounts,setAccounts]=useState<Account[]>([]),[periodId,setPeriodId]=useState('')
 const [results,setResults]=useState<Report|null>(null),[balance,setBalance]=useState<Report|null>(null),[cashflow,setCashflow]=useState<Report|null>(null),[trial,setTrial]=useState<Report|null>(null),[ledger,setLedger]=useState<Report|null>(null),[indicators,setIndicators]=useState<Report|null>(null)
 const [loading,setLoading]=useState(false),[error,setError]=useState('')
 const [periodYear,setPeriodYear]=useState(String(new Date().getFullYear())),[periodMonth,setPeriodMonth]=useState(String(new Date().getMonth()+1))
 const [closeYear,setCloseYear]=useState(String(new Date().getFullYear()-1)),[readiness,setReadiness]=useState<CloseReadiness|null>(null)
 const [periodActionLoading,setPeriodActionLoading]=useState(false),[periodNotice,setPeriodNotice]=useState(''),[periodError,setPeriodError]=useState('')
 async function request(path:string){const r=await fetch(API_URL+path,{headers:{Authorization:'Bearer '+token}});const data=await r.json();if(!r.ok)throw new Error(data.detail||'No fue posible consultar el informe.');return data}

 async function periodAction(path:string,method:'POST',body?:Record<string,number>){
  const response=await fetch(API_URL+path,{method,headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined})
  const data=await response.json()
  if(!response.ok)throw new Error(data.detail||'No fue posible completar la operación.')
  return data
 }
 async function createAccountingPeriod(){
  setPeriodActionLoading(true);setPeriodError('');setPeriodNotice('')
  try{
   const data=await periodAction('/periods','POST',{year:Number(periodYear),month:Number(periodMonth)})
   setPeriodNotice(data.message||'Período creado.')
   await loadOptions()
  }catch(e){setPeriodError(e instanceof Error?e.message:'Error creando el período.')}
  finally{setPeriodActionLoading(false)}
 }
 async function checkAnnualClose(){
  setPeriodActionLoading(true);setPeriodError('');setPeriodNotice('')
  try{setReadiness(await request('/periods/annual-close-readiness/'+closeYear))}
  catch(e){setPeriodError(e instanceof Error?e.message:'No fue posible validar el cierre.')}
  finally{setPeriodActionLoading(false)}
 }
 async function executeAnnualClose(){
  if(!readiness?.ready||!window.confirm('¿Confirmas el cierre contable del ejercicio '+closeYear+'? Se generará un comprobante inmutable y se cerrará diciembre.'))return
  setPeriodActionLoading(true);setPeriodError('');setPeriodNotice('')
  try{
   const data=await periodAction('/periods/annual-close/'+closeYear,'POST')
   setPeriodNotice(data.message+' Comprobante #'+data.voucher_number+'.')
   setReadiness(null);await loadOptions()
  }catch(e){setPeriodError(e instanceof Error?e.message:'Error ejecutando el cierre anual.')}
  finally{setPeriodActionLoading(false)}
 }
 async function loadOptions(){try{const [p,a]=await Promise.all([request('/periods'),request('/accounts')]);setPeriods(p);setAccounts(a);if(p.length)setPeriodId((current:string)=>current||p.find((x:Period)=>x.status!=='CLOSED')?.id||p[0].id);if(a.length)setAccountCode((current:string)=>current||a[0].code)}catch(e){setError(e instanceof Error?e.message:'No fue posible cargar filtros.')}}
 useEffect(()=>{void loadOptions()},[token])
 async function load(){
  if(end<start){setError('La fecha final no puede ser anterior a la inicial.');return}
  setLoading(true);setError('')
  try{
   const [r,b,c,ind]=await Promise.all([
    request('/reports/income-statement?start_date='+start+'&end_date='+end),
    request('/reports/balance-sheet?as_of_date='+end),
    request('/reports/cash-flow?start_date='+start+'&end_date='+end),
    request('/reports/financial-indicators?as_of_date='+end+'&start_date='+start+'&end_date='+end)
   ])
   setResults(r);setBalance(b);setCashflow(c);setIndicators(ind)
   if(periodId)setTrial(await request('/reports/trial-balance?accounting_period_id='+periodId))
   else setTrial(null)
   if(accountCode)setLedger(await request('/reports/general-ledger?account_code='+encodeURIComponent(accountCode)+'&start_date='+start+'&end_date='+end))
   else setLedger(null)
  }catch(e){setError(e instanceof Error?e.message:'Error consultando informes.')}
  finally{setLoading(false)}
 }
 useEffect(()=>{if(periods.length&&accounts.length)void load()},[periodId,accountCode])
 const tabs:[Tab,string][]=[['RESULTS','Estado de resultados'],['BALANCE','Balance general'],['CASHFLOW','Flujo de efectivo'],['TRIAL','Balance de prueba'],['LEDGER','Libro mayor'],['INDICATORS','Indicadores financieros']]
 const amount=(v:any)=>money.format(Number(v||0))
 return <>
  <div className="page-heading"><div><div className="eyebrow">CONTABILIDAD</div><h1>Informes financieros</h1><p>Reportes calculados desde comprobantes contabilizados en AquaConta.</p></div><button className="cash-refresh" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
  {error&&<div className="login-error account-alert">{error}</div>}
  <section className="panel report-filter-panel"><div className="panel-heading"><div><h2>Administración de períodos y cierre anual</h2><p>Crea meses faltantes y valida el ejercicio antes de generar el comprobante de cierre.</p></div></div>
   {periodError&&<div className="login-error account-alert">{periodError}</div>}{periodNotice&&<div className="notice">{periodNotice}</div>}
   <div className="voucher-meta"><label>Año del período<input type="number" min="2000" max="2200" value={periodYear} onChange={e=>setPeriodYear(e.target.value)}/></label><label>Mes<select value={periodMonth} onChange={e=>setPeriodMonth(e.target.value)}>{Array.from({length:12},(_,i)=><option key={i+1} value={i+1}>{String(i+1).padStart(2,'0')}</option>)}</select></label><button className="login-submit" disabled={periodActionLoading||role==='VIEWER'} onClick={()=>void createAccountingPeriod()}>{periodActionLoading?'Procesando…':'Crear período'}</button></div>
   <div className="voucher-meta"><label>Año a validar<input type="number" min="2000" max="2200" value={closeYear} onChange={e=>{setCloseYear(e.target.value);setReadiness(null)}}/></label><button className="cash-refresh" disabled={periodActionLoading} onClick={()=>void checkAnnualClose()}>{periodActionLoading?'Validando…':'Validar cierre anual'}</button><button className="login-submit" disabled={periodActionLoading||role!=='OWNER'&&role!=='ADMIN'||!readiness?.ready} onClick={()=>void executeAnnualClose()}>Ejecutar cierre anual</button></div>
   {readiness&&<div className={readiness.ready?'notice':'login-error account-alert'}><b>{readiness.ready?'Ejercicio listo para cierre':'Cierre bloqueado'}</b><p>Períodos encontrados: {readiness.periods_found}/12 · Resultado antes del cierre: {money.format(Number(readiness.annual_result_before_close))}</p>{readiness.blockers.length>0&&<ul>{readiness.blockers.map((item,i)=><li key={i}>{item}</li>)}</ul>}</div>}
   <p className="muted-tag">El cierre solo está disponible para OWNER/ADMIN después del 31 de diciembre, con enero–noviembre cerrados y diciembre abierto. La operación genera un comprobante CLOSING inmutable y no se puede deshacer desde el flujo ordinario.</p>
  </section>
  <section className="panel report-filter-panel"><div className="voucher-meta"><label>Desde<input type="date" value={start} onChange={e=>setStart(e.target.value)}/></label><label>Hasta / fecha de corte<input type="date" value={end} onChange={e=>setEnd(e.target.value)}/></label></div><div className="voucher-meta"><label>Periodo para balance de prueba<select value={periodId} onChange={e=>setPeriodId(e.target.value)}><option value="">Seleccionar periodo</option>{periods.map(p=><option key={p.id} value={p.id}>{p.month}/{p.year} · {p.status}</option>)}</select></label><label>Cuenta para libro mayor<select value={accountCode} onChange={e=>setAccountCode(e.target.value)}>{accounts.map(a=><option key={a.id} value={a.code}>{a.code} · {a.name}</option>)}</select></label></div><button className="login-submit" onClick={()=>void load()} disabled={loading}>{loading?'Consultando…':'Consultar informes'}</button></section>
  <div className="report-tabs">{tabs.map(([id,label])=><button key={id} className={tab===id?'selected':''} onClick={()=>setTab(id)}>{label}</button>)}</div>
  {loading&&!results?<div className="table-empty">Calculando informes…</div>:<>
  {tab==='RESULTS'&&results&&<><section className="metric-grid"><Metric title="Ingresos" value={amount(results.revenue)} note="Ingresos contabilizados" tone="green"/><Metric title="Costos de producción y ventas" value={amount(results.total_costs)} note="Costos registrados" tone="orange"/><Metric title="Gastos operativos" value={amount(results.operating_expenses)} note="Gastos del periodo" tone="blue"/><Metric title="Resultado neto" value={amount(results.net_result)} note="Ingresos menos costos y gastos" tone="purple"/></section><ReportTable title="Detalle por cuenta" rows={results.accounts||[]} columns={['code','name','account_type','amount']} labels={['Código','Cuenta','Tipo','Valor']} moneyColumns={['amount']}/></>}
  {tab==='BALANCE'&&balance&&<><section className="metric-grid"><Metric title="Activos" value={amount(balance.total_assets)} note="Saldo a la fecha de corte" tone="green"/><Metric title="Pasivos" value={amount(balance.total_liabilities)} note="Obligaciones reconocidas" tone="orange"/><Metric title="Patrimonio" value={amount(balance.total_equity)} note="Incluye resultado del año" tone="blue"/><Metric title="Ecuación contable" value={balance.is_balanced?'Cuadrada':'Revisar'} note={'Diferencia: '+amount(balance.accounting_equation_difference)} tone="purple"/></section>{[['Activos',balance.assets],['Pasivos',balance.liabilities],['Patrimonio',balance.equity]].map(([title,rows]:any)=><ReportTable key={title} title={title} rows={rows||[]} columns={['code','name','balance']} labels={['Código','Cuenta','Saldo']} moneyColumns={['balance']}/>)}</>}
  {tab==='CASHFLOW'&&cashflow&&<><section className="metric-grid"><Metric title="Operación" value={amount(cashflow.operating_cash_flow)} note="Flujo operativo" tone="green"/><Metric title="Inversión" value={amount(cashflow.investing_cash_flow)} note="Flujo de inversión" tone="blue"/><Metric title="Financiación" value={amount(cashflow.financing_cash_flow)} note="Flujo de financiación" tone="orange"/><Metric title="Cambio neto de efectivo" value={amount(cashflow.net_change_in_cash)} note="Variación del periodo" tone="purple"/></section><p className="cash-note">{cashflow.note}</p>{cashflow.classification_status==='REQUIRES_REVIEW'&&<div className="login-error account-alert"><b>Hay movimientos sin clasificación confiable.</b><p>Valor pendiente de clasificación: {amount(cashflow.unclassified_cash_flow)}. Estos comprobantes no se reparten automáticamente entre actividades.</p><ReportTable title="Comprobantes por revisar" rows={cashflow.unclassified_entries||[]} columns={['date','voucher_number','description','cash_net','reason']} labels={['Fecha','Comprobante','Descripción','Valor neto','Motivo']} moneyColumns={['cash_net']}/></div>}<ReportTable title="Movimientos clasificados" rows={cashflow.movements||[]} columns={['date','voucher_number','description','activity','classification_status','cash_inflow','cash_outflow']} labels={['Fecha','Comprobante','Descripción','Actividad','Estado','Entradas','Salidas']} moneyColumns={['cash_inflow','cash_outflow']}/></>}
  {tab==='TRIAL'&&trial&&<><section className="metric-grid"><Metric title="Total débitos" value={amount(trial.total_debit)} note="Periodo seleccionado" tone="blue"/><Metric title="Total créditos" value={amount(trial.total_credit)} note="Periodo seleccionado" tone="green"/><Metric title="Diferencia" value={amount(trial.difference)} note={trial.is_balanced?'Balance cuadrado':'Requiere revisión'} tone="orange"/></section><ReportTable title="Balance de prueba" rows={trial.accounts||[]} columns={['code','name','debit','credit','balance']} labels={['Código','Cuenta','Débito','Crédito','Saldo']} moneyColumns={['debit','credit','balance']}/></>}
  {tab==='INDICATORS'&&indicators&&<><section className="metric-grid"><Metric title="Capital de trabajo" value={amount(indicators.liquidity?.working_capital)} note="Activos corrientes − pasivos corrientes" tone="green"/><Metric title="Razón corriente" value={indicators.liquidity?.current_ratio?.value===null?'Sin datos':Number(indicators.liquidity?.current_ratio?.value).toLocaleString('es-CO',{maximumFractionDigits:2})+' veces'} note={indicators.liquidity?.current_ratio?.reason||'Capacidad de pago de corto plazo'} tone="blue"/><Metric title="Endeudamiento" value={indicators.leverage?.debt_to_assets_percent?.value===null?'Sin datos':indicators.leverage?.debt_to_assets_percent?.value+'%'} note="Pasivos sobre activos" tone="orange"/><Metric title="Margen neto" value={indicators.profitability?.net_margin_percent?.value===null?'Sin datos':indicators.profitability?.net_margin_percent?.value+'%'} note="Resultado neto sobre ingresos" tone="purple"/></section><div className="dashboard-grid"><section className="panel"><div className="panel-heading"><div><h2>Liquidez</h2><p>Solvencia de corto plazo</p></div></div><ReportTable title="Indicadores de liquidez" rows={[{name:'Activos corrientes',value:indicators.liquidity?.current_assets},{name:'Pasivos corrientes',value:indicators.liquidity?.current_liabilities},{name:'Capital de trabajo',value:indicators.liquidity?.working_capital},{name:'Activos rápidos',value:indicators.liquidity?.quick_assets},{name:'Prueba ácida',value:indicators.liquidity?.quick_ratio?.value===null?'Sin datos':indicators.liquidity?.quick_ratio?.value+' veces'}]} columns={['name','value']} labels={['Concepto','Valor']}/></section><section className="panel"><div className="panel-heading"><div><h2>Rentabilidad y estructura</h2><p>Resultado del periodo y estructura de financiación</p></div></div><ReportTable title="Indicadores" rows={[{name:'Activos totales',value:indicators.leverage?.total_assets},{name:'Pasivos totales',value:indicators.leverage?.total_liabilities},{name:'Patrimonio',value:indicators.leverage?.total_equity},{name:'Resultado bruto',value:indicators.profitability?.gross_result},{name:'Resultado operativo',value:indicators.profitability?.operating_result},{name:'Resultado neto',value:indicators.profitability?.net_result},{name:'Margen bruto',value:indicators.profitability?.gross_margin_percent?.value===null?'Sin datos':indicators.profitability?.gross_margin_percent?.value+'%'},{name:'Margen operativo',value:indicators.profitability?.operating_margin_percent?.value===null?'Sin datos':indicators.profitability?.operating_margin_percent?.value+'%'}]} columns={['name','value']} labels={['Concepto','Valor']}/></section></div><section className="panel"><div className="panel-heading"><div><h2>Limitaciones de interpretación</h2><p>Indicadores disponibles según la información contable registrada.</p></div></div><ul className="report-limitations">{(indicators.limitations||[]).map((x:string,i:number)=><li key={i}>{x}</li>)}</ul></section></>}
  {tab==='LEDGER'&&ledger&&<><section className="panel"><div className="panel-heading"><div><h2>{ledger.account?.code} · {ledger.account?.name}</h2><p>Saldo inicial: {amount(ledger.opening_balance)} · Saldo final: {amount(ledger.closing_balance)}</p></div></div></section><ReportTable title="Movimientos del mayor" rows={ledger.movements||[]} columns={['date','voucher_number','description','debit','credit','running_balance']} labels={['Fecha','Comprobante','Descripción','Débito','Crédito','Saldo acumulado']} moneyColumns={['debit','credit','running_balance']}/></>}
  </>}
 </>
}
function Metric({title,value,note,tone}:{title:string;value:string;note:string;tone:string}){return <div className={'metric-card report-metric '+tone}><div className="metric-top"><span>{title}</span></div><strong>{value}</strong><small>{note}</small></div>}
function ReportTable({title,rows,columns,labels,moneyColumns=[]}:{title:string;rows:any[];columns:string[];labels:string[];moneyColumns?:string[]}){return <section className="panel report-table-panel"><div className="panel-heading"><div><h2>{title}</h2><p>{rows.length} registros</p></div></div>{!rows.length?<div className="table-empty">No hay movimientos para los filtros seleccionados.</div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr>{labels.map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={row.account_id||row.entry_id||row.voucher_number||i}>{columns.map(col=><td key={col}>{moneyColumns.includes(col)?money.format(Number(row[col]||0)):String(row[col]??'—')}</td>)}</tr>)}</tbody></table></div>}</section>}
