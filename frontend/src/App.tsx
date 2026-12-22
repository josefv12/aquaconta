import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import VouchersPage from './pages/VouchersPage'
import CashBankPage from './pages/CashBankPage'
import ThirdPartiesPage from './pages/ThirdPartiesPage'
import ReceivablesPayablesPage from './pages/ReceivablesPayablesPage'
import ReportsPage from './pages/ReportsPage'
import BankReconciliationPage from './pages/BankReconciliationPage'
import BudgetsPage from './pages/BudgetsPage'
import LoansPage from './pages/LoansPage'
import ManualExpensesPage from './pages/ManualExpensesPage'
import UsersPage from './pages/UsersPage'
import { Activity, ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Banknote, BookOpen, ChartNoAxesCombined, ChevronDown, CircleHelp, Fish, Landmark, LayoutDashboard, LogOut, Menu, Package, Settings, ShieldCheck, Wallet, Users } from 'lucide-react'

type NavItem = { label: string; icon: typeof LayoutDashboard }
type Session = { access_token: string; user: { full_name: string; email: string }; business: { name: string; role: string } }
const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const sections: { title: string; items: NavItem[] }[] = [
  { title: 'GENERAL', items: [{ label: 'Panel principal', icon: LayoutDashboard }, { label: 'Ciclos productivos', icon: Fish }] },
  { title: 'FINANZAS', items: [{ label: 'Caja y bancos', icon: Wallet }, { label: 'Conciliación bancaria', icon: ArrowLeftRight }, { label: 'Clientes y proveedores', icon: Users }, { label: 'Movimientos', icon: ArrowLeftRight }, { label: 'Cuentas por cobrar', icon: ArrowDownLeft }, { label: 'Cuentas por pagar', icon: ArrowUpRight }, { label: 'Costos de producción', icon: Package }, { label: 'Gastos', icon: Banknote }, { label: 'Gastos Biofloc', icon: Package }, { label: 'Presupuestos', icon: ChartNoAxesCombined }, { label: 'Obligaciones financieras', icon: Landmark }] },
  { title: 'CONTABILIDAD', items: [{ label: 'Plan de cuentas', icon: BookOpen }, { label: 'Comprobantes', icon: BookOpen }, { label: 'Informes financieros', icon: ChartNoAxesCombined }] },
  { title: 'ADMINISTRACIÓN', items: [{ label: 'Usuarios', icon: Users }] },
]
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  if (window.location.pathname === '/activar-cuenta') return <ActivateAccountPage />
  if (!session) return <LoginScreen onLogin={setSession} />
  return <Dashboard session={session} onLogout={() => setSession(null)} />
}

function ActivateAccountPage() {
  const token = new URLSearchParams(window.location.search).get('token') || ''
  const [password,setPassword]=useState('')
  const [confirm,setConfirm]=useState('')
  const [error,setError]=useState('')
  const [done,setDone]=useState(false)
  const [saving,setSaving]=useState(false)
  async function submit(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setError('')
    if(password!==confirm){setError('Las contraseñas no coinciden.');return}
    setSaving(true)
    try{const response=await fetch(API_URL+'/users/activate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token,password})});const body=await response.json();if(!response.ok)throw new Error(body.detail||'No fue posible activar la cuenta.');setDone(true)}catch(e){setError(e instanceof Error?e.message:'Error de conexión.')}finally{setSaving(false)}
  }
  return <div className="login-shell"><div className="login-card"><div className="login-brand"><div className="brand-mark"><Fish size={24}/></div><div><strong>AquaConta</strong><small>ACTIVACIÓN DE CUENTA</small></div></div>{done?<><div className="login-copy"><span>CUENTA ACTIVADA</span><h1>Ya puedes ingresar.</h1><p>Tu contraseña quedó configurada de forma segura.</p></div><a className="login-submit activate-link" href="/">Ir al inicio de sesión</a></>:<><div className="login-copy"><span>ACCESO SEGURO</span><h1>Activa tu cuenta.</h1><p>Elige una contraseña de al menos 12 caracteres. Este enlace es de un solo uso.</p></div><form className="login-form" onSubmit={submit}><label>Nueva contraseña<input type="password" minLength={12} maxLength={128} autoComplete="new-password" value={password} onChange={e=>setPassword(e.target.value)} required/></label><label>Confirmar contraseña<input type="password" minLength={12} maxLength={128} autoComplete="new-password" value={confirm} onChange={e=>setConfirm(e.target.value)} required/></label>{error&&<div className="login-error">{error}</div>}<button className="login-submit" disabled={saving||!token}>{saving?'Activando…':'Activar cuenta'}</button></form></>}</div></div>
}

function LoginScreen({ onLogin }: { onLogin: (session: Session) => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(''); setLoading(true)
    try {
      const response = await fetch(`${API_URL}/auth/login`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password }) })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'No fue posible iniciar sesión.')
      onLogin(data as Session)
    } catch (err) { setError(err instanceof Error ? err.message : 'Error de conexión con AquaConta.') }
    finally { setLoading(false) }
  }
  return <div className="login-shell"><div className="login-card"><div className="login-brand"><div className="brand-mark"><Fish size={24}/></div><div><strong>AquaConta</strong><small>GESTIÓN FINANCIERA</small></div></div><div className="login-copy"><span>BIENVENIDO</span><h1>Tu operación, bajo control.</h1><p>Ingresa para administrar las finanzas y la contabilidad de tu negocio.</p></div><form onSubmit={submit} className="login-form"><label>Correo electrónico<input type="email" autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} placeholder="correo@empresa.com" required/></label><label>Contraseña<input type="password" autoComplete="current-password" value={password} onChange={e => setPassword(e.target.value)} placeholder="Tu contraseña" required/></label>{error && <div className="login-error">{error}</div>}<button className="login-submit" disabled={loading}>{loading ? 'Ingresando…' : 'Iniciar sesión'}</button></form><div className="login-foot"><ShieldCheck size={14}/> Acceso privado y protegido</div></div><div className="login-bottom">AquaConta · Control financiero y contable piscícola</div></div>
}

function Dashboard({ session, onLogout }: { session: Session; onLogout: () => void }) {
  const [active, setActive] = useState(session.business.role === 'INTEGRATION_OPERATOR' ? 'Ciclos productivos' : 'Panel principal')
  const [menuOpen, setMenuOpen] = useState(false)
  const [period, setPeriod] = useState('Este mes')
  const [dashboardData,setDashboardData]=useState<{cash:number;revenue:number;expenses:number;receivables:number;cycles:Array<{cycle_code:string;status:string;direct_cost?:string|null;harvested_kg?:string|null;sold_kg?:string|null;cost_per_kg?:string|null}>;movements:Array<{id:string;date:string;voucher_number:number;description:string;memo:string|null;amount:string;account_name:string}>;warnings:string[]}|null>(null)
  const [dashboardLoading,setDashboardLoading]=useState(true)
  const [dashboardError,setDashboardError]=useState('')
  useEffect(()=>{
    let cancelled=false
    async function loadDashboard(){
      setDashboardLoading(true);setDashboardError('')
      const now=new Date(),end=[now.getFullYear(),String(now.getMonth()+1).padStart(2,'0'),String(now.getDate()).padStart(2,'0')].join('-')
      const startDate=new Date(now.getFullYear(),now.getMonth(),1)
      if(period==='Últimos 3 meses')startDate.setMonth(startDate.getMonth()-2,1)
      if(period==='Este año')startDate.setMonth(0,1)
      const start=[startDate.getFullYear(),String(startDate.getMonth()+1).padStart(2,'0'),'01'].join('-')
      const headers={Authorization:'Bearer '+session.access_token}
      async function get(path:string){const response=await fetch(API_URL+path,{headers});const body=await response.json();if(!response.ok)throw new Error(body.detail||'No se pudo consultar '+path);return body}
      const results=await Promise.allSettled([
        get('/cash-accounts'),
        get('/reports/income-statement?start_date='+start+'&end_date='+end),
        get('/financial-documents?kind=RECEIVABLE'),
        get('/integrations/biofloc/status')
      ])
      if(cancelled)return
      const warnings:string[]=[]
      const cash=results[0].status==='fulfilled'?results[0].value:null
      const income=results[1].status==='fulfilled'?results[1].value:null
      const receivables=results[2].status==='fulfilled'?results[2].value:null
      const biofloc=results[3].status==='fulfilled'?results[3].value:null
      results.forEach((r,i)=>{if(r.status==='rejected')warnings.push(['Caja y bancos','Estado de resultados','Cartera','Integración Biofloc'][i]+': '+(r.reason instanceof Error?r.reason.message:'Error de consulta'))})
      setDashboardData({
        cash:Number(cash?.total_balance||0),
        revenue:Number(income?.revenue||0),
        expenses:Number(income?.total_costs||0)+Number(income?.operating_expenses||0),
        receivables:Number(receivables?.outstanding_total||0),
        cycles:Array.isArray(biofloc?.cycles)?biofloc.cycles:[],
        movements:Array.isArray(cash?.movements)?cash.movements.slice(0,8):[],
        warnings
      })
      setDashboardError(warnings.length?'Algunos indicadores no pudieron actualizarse. Revisa los avisos.':'')
      setDashboardLoading(false)
    }
    void loadDashboard()
    return ()=>{cancelled=true}
  },[session.access_token,period])
  return <div className="shell">
    <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
      <div className="brand"><div className="brand-mark"><Fish size={23}/></div><div><strong>AquaConta</strong><small>GESTIÓN FINANCIERA</small></div></div>
      <div className="business-switch"><div className="business-avatar">AC</div><div><b>{session.business.name}</b><small>Cuenta principal</small></div><ChevronDown size={16}/></div>
      <nav>{sections.filter(section => session.business.role === 'INTEGRATION_OPERATOR' ? section.title === 'GENERAL' : section.title !== 'ADMINISTRACIÓN' || ['OWNER','ADMIN'].includes(session.business.role)).map(section => <div className="nav-section" key={section.title}><span className="nav-heading">{section.title}</span>{section.items.map(item => <button key={item.label} className={`nav-link ${active === item.label ? 'selected' : ''}`} onClick={() => { setActive(item.label); setMenuOpen(false) }}><item.icon size={18}/><span>{item.label}</span></button>)}</div>)}</nav>
      <div className="sidebar-bottom"><button className="nav-link"><Settings size={18}/>Configuración</button><button className="nav-link"><CircleHelp size={18}/>Ayuda</button><div className="profile"><div className="profile-avatar">{session.user.full_name.slice(0,1).toUpperCase()}</div><div><b>{session.user.full_name}</b><small>{session.business.role}</small></div><button className="logout-icon" title="Cerrar sesión" onClick={onLogout}><LogOut size={16}/></button></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><button className="mobile-menu" onClick={() => setMenuOpen(!menuOpen)}><Menu/></button><div className="breadcrumbs">AquaConta <span>/</span> <b>{active}</b></div><div className="top-actions"><span className="secure"><ShieldCheck size={15}/> Sesión protegida</span><button className="logout-button" onClick={onLogout}>Cerrar sesión</button><div className="top-avatar">{session.user.full_name.slice(0,1).toUpperCase()}</div></div></header>
      <div className="content">
        {active === "Usuarios" ? <UsersPage token={session.access_token}/> : active === "Plan de cuentas" ? <AccountsPage token={session.access_token}/> : active === "Comprobantes" ? <VouchersPage token={session.access_token}/> : active === "Caja y bancos" ? <CashBankPage token={session.access_token} onOpenVouchers={() => setActive("Comprobantes")}/> : active === "Conciliación bancaria" ? <BankReconciliationPage token={session.access_token}/> : active === "Movimientos" ? <VouchersPage token={session.access_token}/> : active === "Clientes y proveedores" ? <ThirdPartiesPage token={session.access_token}/> : active === "Cuentas por cobrar" ? <ReceivablesPayablesPage token={session.access_token} kind="RECEIVABLE"/> : active === "Cuentas por pagar" ? <ReceivablesPayablesPage token={session.access_token} kind="PAYABLE"/> : active === "Informes financieros" ? <ReportsPage token={session.access_token} role={session.business.role}/> : active === "Ciclos productivos" ? <BioflocIntegrationPage token={session.access_token}/> : active === "Costos de producción" ? <ProductionCostsPage token={session.access_token}/> : active === "Gastos" ? <ManualExpensesPage token={session.access_token}/> : active === "Gastos Biofloc" ? <BioflocExpensesPage token={session.access_token}/> : active === "Presupuestos" ? <BudgetsPage token={session.access_token}/> : active === "Obligaciones financieras" ? <LoansPage token={session.access_token}/> : active === "Panel principal" ? <>
        <div className="page-heading"><div><div className="eyebrow">RESUMEN FINANCIERO</div><h1>{active}</h1><p>Controla la salud financiera de tu operación piscícola.</p></div><select value={period} onChange={e => setPeriod(e.target.value)}><option>Este mes</option><option>Últimos 3 meses</option><option>Este año</option></select></div>
        {dashboardError&&<div className="login-error account-alert">{dashboardError} {dashboardData?.warnings.map((w,i)=><div key={i}>{w}</div>)}</div>}
        <section className="metric-grid"><Metric title="Saldo disponible" value={dashboardLoading?'Cargando…':money.format(dashboardData?.cash||0)} icon={<Wallet/>} note="Saldo contable de caja y bancos" tone="green"/><Metric title="Ingresos del periodo" value={dashboardLoading?'Cargando…':money.format(dashboardData?.revenue||0)} icon={<ArrowDownLeft/>} note="Cuentas de ingreso contabilizadas" tone="blue"/><Metric title="Egresos del periodo" value={dashboardLoading?'Cargando…':money.format(dashboardData?.expenses||0)} icon={<ArrowUpRight/>} note="Costos y gastos contabilizados" tone="orange"/><Metric title="Por cobrar" value={dashboardLoading?'Cargando…':money.format(dashboardData?.receivables||0)} icon={<Banknote/>} note="Saldo pendiente documentado" tone="purple"/></section>
        <div className="dashboard-grid"><section className="panel chart-panel"><div className="panel-heading"><div><h2>Resumen del periodo</h2><p>Valores calculados desde comprobantes contabilizados</p></div><span className="muted-tag">{period}</span></div><div className="dashboard-period-summary"><div><span>Ingresos</span><b>{money.format(dashboardData?.revenue||0)}</b></div><div><span>Costos y gastos</span><b>{money.format(dashboardData?.expenses||0)}</b></div><div><span>Resultado operativo aproximado</span><b>{money.format((dashboardData?.revenue||0)-(dashboardData?.expenses||0))}</b></div></div><p className="cash-note">El resultado es una lectura del estado de resultados para el rango seleccionado; no sustituye el cierre contable ni incluye movimientos no contabilizados.</p></section><section className="panel"><div className="panel-heading"><div><h2>Ciclos productivos</h2><p>Datos sincronizados desde Biofloc ERP</p></div><button className="text-button" onClick={() => setActive('Ciclos productivos')}>Ver ciclos →</button></div>{dashboardLoading?<div className="table-empty">Consultando ciclos…</div>:!dashboardData?.cycles.length?<div className="empty-state"><div className="empty-icon"><Fish size={24}/></div><b>No hay ciclos sincronizados</b><span>Ejecuta la sincronización desde el módulo de ciclos.</span></div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Ciclo</th><th>Estado</th><th>Costo directo</th><th>Kg cosechados</th></tr></thead><tbody>{dashboardData.cycles.filter(c=>String(c.status).toUpperCase()==='ACTIVO').slice(0,6).map((c,i)=><tr key={c.cycle_code+i}><td><b>{c.cycle_code}</b></td><td>{c.status}</td><td>{c.direct_cost?money.format(Number(c.direct_cost)):'—'}</td><td>{c.harvested_kg?Number(c.harvested_kg).toLocaleString('es-CO'):'—'}</td></tr>)}</tbody></table></div>}</section></div>
        <section className="panel activity-panel"><div className="panel-heading"><div><h2>Movimientos recientes</h2><p>Últimos movimientos contabilizados en caja y bancos</p></div><button className="text-button" onClick={() => setActive('Caja y bancos')}>Ver caja y bancos →</button></div>{dashboardLoading?<div className="table-empty">Consultando movimientos…</div>:!dashboardData?.movements.length?<div className="table-empty"><div className="empty-icon small"><ArrowLeftRight size={19}/></div><span>No hay movimientos de caja o bancos contabilizados.</span></div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Fecha</th><th>Comprobante</th><th>Descripción</th><th>Cuenta</th><th>Valor neto</th></tr></thead><tbody>{dashboardData.movements.map(m=><tr key={m.id}><td>{m.date}</td><td>#{m.voucher_number}</td><td>{m.memo||m.description}</td><td>{m.account_name}</td><td className={Number(m.amount)>=0?'cash-positive':'cash-negative'}>{money.format(Number(m.amount))}</td></tr>)}</tbody></table></div>}</section>
        <footer>AquaConta <span>•</span> Gestión financiera y contable <span>•</span> COP</footer>
        </> : <section className="panel module-placeholder"><div className="eyebrow">AQUACONTA</div><h2>{active}</h2><p>Este apartado aún no tiene una pantalla conectada. Los módulos financieros disponibles están en el menú principal.</p></section>}
      </div>
    </main>
  </div>
}



type BioflocExpenseAllocation = {id:string;target_cycle_id:string;source_cycle_id:string;cycle_code:string;amount:string;notes:string|null}
type BioflocExpense = {
  record_id:string;source_id:string;date:string|null;category_name:string|null;description:string|null;
  amount:string;provider:string|null;source_cycle_id:string|null;source_tank_id:string|null;
  destination:"CYCLE"|"TANK_PENDING"|"GENERAL";allocations:BioflocExpenseAllocation[];
  allocated_amount:string;remaining_to_allocate:string
}
type BioflocExpenseResponse = {
  items:BioflocExpense[]
  totals:{direct_cycle:string;tank_pending:string;general:string;allocated:string;unallocated:string;total:string;count:number}
  allocation_note:string
}
type AllocationCycle = {id:string;source_cycle_id:string;cycle_code:string;status:string}
function BioflocExpensesPage({token}:{token:string}) {
  const [data,setData]=useState<BioflocExpenseResponse|null>(null)
  const [cycles,setCycles]=useState<AllocationCycle[]>([])
  const [loading,setLoading]=useState(true)
  const [saving,setSaving]=useState(false)
  const [error,setError]=useState("")
  const [notice,setNotice]=useState("")
  const [selectedRecord,setSelectedRecord]=useState("")
  const [targetCycle,setTargetCycle]=useState("")
  const [allocationMode,setAllocationMode]=useState("EQUAL")
  const [amount,setAmount]=useState("")
  const [notes,setNotes]=useState("")
  const [editing,setEditing]=useState<string|null>(null)
  const [editAmount,setEditAmount]=useState("")
  const [editNotes,setEditNotes]=useState("")
  async function load(){
    setLoading(true);setError("")
    try{
      const [expenseResponse,cycleResponse]=await Promise.all([
        fetch(`${API_URL}/integrations/biofloc/expenses`,{headers:{Authorization:`Bearer ${token}`}}),
        fetch(`${API_URL}/integrations/biofloc/status`,{headers:{Authorization:`Bearer ${token}`}})
      ])
      const expenseBody=await expenseResponse.json(),cycleBody=await cycleResponse.json()
      if(!expenseResponse.ok)throw new Error(expenseBody.detail||"No fue posible consultar los gastos.")
      if(!cycleResponse.ok)throw new Error(cycleBody.detail||"No fue posible consultar los ciclos.")
      setData(expenseBody as BioflocExpenseResponse)
      setCycles((cycleBody.cycles||[]).map((x:BioflocCycle&{id?:string})=>({id:x.id||"",source_cycle_id:x.source_cycle_id,cycle_code:x.cycle_code,status:x.status})).filter((x:AllocationCycle)=>x.id&&String(x.status||"").trim().toUpperCase()==="ACTIVO"))
    }catch(err){setError(err instanceof Error?err.message:"Error de conexión.")}
    finally{setLoading(false)}
  }
  useEffect(()=>{void load()},[token])
  async function createAllocation(event:FormEvent<HTMLFormElement>){
    event.preventDefault();if(!selectedRecord)return
    setSaving(true);setError("");setNotice("")
    try{
      const response=await fetch(`${API_URL}/integrations/biofloc/expenses/${selectedRecord}/allocations`,{
        method:"POST",headers:{"Content-Type":"application/json",Authorization:`Bearer ${token}`},
        body:JSON.stringify({target_cycle_id:targetCycle,amount,notes:notes||null})
      })
      const body=await response.json();if(!response.ok)throw new Error(body.detail||"No se pudo asignar el gasto.")
      setNotice("Asignación guardada.");setSelectedRecord("");setAmount("");setNotes("");await load()
    }catch(err){setError(err instanceof Error?err.message:"Error al guardar la asignación.")}
    finally{setSaving(false)}
  }
  async function createAutomaticAllocation(){
    if(!selectedRecord)return
    setSaving(true);setError("");setNotice("")
    try{
      const response=await fetch(`${API_URL}/integrations/biofloc/expenses/${selectedRecord}/allocations/automatic`,{
        method:"POST",headers:{"Content-Type":"application/json",Authorization:`Bearer ${token}`},
        body:JSON.stringify({method:allocationMode,notes:notes||null})
      })
      const body=await response.json();if(!response.ok)throw new Error(body.detail||"No se pudo distribuir el gasto.")
      setNotice(`Gasto distribuido entre ${body.active_cycles} ciclos activos. Total asignado: ${money.format(Number(body.total))}.`)
      setSelectedRecord("");setAmount("");setNotes("");await load()
    }catch(err){setError(err instanceof Error?err.message:"Error al distribuir el gasto.")}
    finally{setSaving(false)}
  }
  async function updateAllocation(recordId:string,allocationId:string){
    setSaving(true);setError("");setNotice("")
    try{
      const response=await fetch(`${API_URL}/integrations/biofloc/expenses/${recordId}/allocations/${allocationId}`,{
        method:"PUT",headers:{"Content-Type":"application/json",Authorization:`Bearer ${token}`},
        body:JSON.stringify({amount:editAmount,notes:editNotes||null})
      })
      const body=await response.json();if(!response.ok)throw new Error(body.detail||"No se pudo actualizar la asignación.")
      setEditing(null);setNotice("Asignación actualizada.");await load()
    }catch(err){setError(err instanceof Error?err.message:"Error al actualizar.")}
    finally{setSaving(false)}
  }
  async function deleteAllocation(recordId:string,allocationId:string){
    if(!window.confirm("¿Eliminar esta distribución manual?"))return
    setSaving(true);setError("");setNotice("")
    try{
      const response=await fetch(`${API_URL}/integrations/biofloc/expenses/${recordId}/allocations/${allocationId}`,{method:"DELETE",headers:{Authorization:`Bearer ${token}`}})
      const body=await response.json();if(!response.ok)throw new Error(body.detail||"No se pudo eliminar la asignación.")
      setNotice("Asignación eliminada.");await load()
    }catch(err){setError(err instanceof Error?err.message:"Error al eliminar.")}
    finally{setSaving(false)}
  }
  const destinationLabel=(value:BioflocExpense["destination"])=>value==="CYCLE"?"Costo directo de ciclo":value==="TANK_PENDING"?"Estanque · pendiente":"Gasto general"
  const allocatable=(item:BioflocExpense)=>item.destination!=="CYCLE"&&Number(item.remaining_to_allocate)>0
  return <div>
    <div className="page-heading"><div><div className="eyebrow">FINANZAS · INTEGRACIÓN BIOFLOC</div><h1>Gastos</h1><p>Gastos originales de Biofloc y distribución porcentual entre ciclos productivos.</p></div><button className="text-button" onClick={()=>void load()} disabled={loading||saving}>Actualizar ↻</button></div>
    {error&&<div className="login-error account-alert">{error}</div>}{notice&&<div className="notice">{notice}</div>}
    {loading?<section className="panel"><p>Consultando gastos sincronizados…</p></section>:data?<>
      <div className="notice"><Activity size={17}/><span>{data.allocation_note}</span></div>
      <section className="metric-grid">
        <Metric title="Total de gastos" value={money.format(Number(data.totals.total))} icon={<Banknote/>} note={`${data.totals.count} registros de Biofloc`} tone="blue"/>
        <Metric title="Costos directos" value={money.format(Number(data.totals.direct_cycle))} icon={<Fish/>} note="Ya incluidos en el costo del lote" tone="green"/>
        <Metric title="Pendiente por estanque" value={money.format(Number(data.totals.tank_pending))} icon={<Package/>} note="Sin distribuir" tone="orange"/>
        <Metric title="Gastos generales" value={money.format(Number(data.totals.general))} icon={<Wallet/>} note="Sin lote ni estanque" tone="purple"/>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Distribución registrada</h2><p>Distribuciones automáticas por porcentaje igual y ajustes manuales.</p></div></div>
        <div className="metric-grid"><Metric title="Total asignado" value={money.format(Number(data.totals.allocated))} icon={<Activity/>} note="Porcentajes iguales entre ciclos activos" tone="green"/><Metric title="Saldo por asignar" value={money.format(Number(data.totals.unallocated))} icon={<Wallet/>} note="Gastos generales y de estanque" tone="orange"/></div>
        <div className="account-form">
          <label>Gasto origen<select required value={selectedRecord} onChange={e=>setSelectedRecord(e.target.value)}><option value="">Selecciona un gasto pendiente</option>{data.items.filter(allocatable).map(item=><option key={item.record_id} value={item.record_id}>{item.date||"Sin fecha"} · {item.description||"Gasto"} · Saldo {money.format(Number(item.remaining_to_allocate))}</option>)}</select></label>
          <div className="cash-note">Distribución automática en partes iguales entre los ciclos activos compatibles. El sistema ajusta los centavos para que el total asignado coincida exactamente con el gasto original.</div>
          <button type="button" className="login-submit" disabled={saving||!selectedRecord||cycles.length===0} onClick={()=>void createAutomaticAllocation()}>{saving?"Distribuyendo…":"Distribuir por porcentaje igual"}</button>
          <details><summary>Realizar un ajuste manual</summary>
            <form className="account-form" onSubmit={createAllocation}>
              <label>Ciclo destino<select required value={targetCycle} onChange={e=>setTargetCycle(e.target.value)}><option value="">Selecciona ciclo</option>{cycles.map(cycle=><option key={cycle.id} value={cycle.id}>{cycle.cycle_code} · {cycle.status}</option>)}</select></label>
              <label>Valor a asignar<input type="number" min="0.01" step="0.01" required value={amount} onChange={e=>setAmount(e.target.value)} placeholder="0"/></label>
              <label>Nota (opcional)<input value={notes} onChange={e=>setNotes(e.target.value)} placeholder="Criterio de distribución"/></label>
              <button className="login-submit" disabled={saving||!selectedRecord||!targetCycle}>{saving?"Guardando…":"Agregar distribución manual"}</button>
            </form>
          </details>
        </div>
      </section>
      <section className="panel activity-panel"><div className="panel-heading"><div><h2>Registro de gastos</h2><p>Origen Biofloc y saldo de distribución.</p></div></div>
        {data.items.length===0?<div className="empty-state"><div className="empty-icon"><Banknote size={24}/></div><b>No hay gastos sincronizados</b><span>Ejecuta una sincronización desde Ciclos productivos. Si Biofloc no tiene gastos, esta tabla permanecerá vacía.</span></div>:
        <div className="table-wrap"><table><thead><tr><th>Fecha</th><th>Concepto</th><th>Categoría</th><th>Destino</th><th>Valor</th><th>Asignado</th><th>Pendiente</th></tr></thead><tbody>{data.items.map(item=><tr key={item.record_id}><td>{item.date||"—"}</td><td>{item.description||"—"}<small>{item.provider||""}</small></td><td>{item.category_name||"Sin categoría"}</td><td>{destinationLabel(item.destination)}</td><td>{money.format(Number(item.amount))}</td><td>{money.format(Number(item.allocated_amount))}</td><td>{money.format(Number(item.remaining_to_allocate))}</td></tr>)}</tbody></table></div>}
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Detalle de asignaciones</h2><p>Se pueden editar o retirar mientras el gasto original siga disponible.</p></div></div>
        {data.items.flatMap(item=>item.allocations.map(allocation=><div className="account-inline-editor" key={allocation.id}><b>{item.description||"Gasto"} · {allocation.cycle_code}</b>{editing===allocation.id?<><label>Valor<input type="number" min="0.01" step="0.01" value={editAmount} onChange={e=>setEditAmount(e.target.value)}/></label><label>Nota<input value={editNotes} onChange={e=>setEditNotes(e.target.value)}/></label><button type="button" className="login-submit" disabled={saving} onClick={()=>void updateAllocation(item.record_id,allocation.id)}>Guardar</button><button type="button" className="text-button" onClick={()=>setEditing(null)}>Cancelar</button></>:<><span>{money.format(Number(allocation.amount))} · {allocation.notes||"Sin nota"}</span><button type="button" className="text-button" onClick={()=>{setEditing(allocation.id);setEditAmount(allocation.amount);setEditNotes(allocation.notes||"")}}>Editar</button><button type="button" className="text-button" disabled={saving} onClick={()=>void deleteAllocation(item.record_id,allocation.id)}>Eliminar</button></>}</div>))}
        {!data.items.some(item=>item.allocations.length>0)&&<p className="muted-tag">Todavía no hay asignaciones manuales.</p>}
      </section>
    </>:null}
  </div>
}


type BioflocCycle = { source_cycle_id: string; source_tank_id: string | null; cycle_code: string; status: string; stocking_date: string | null; closing_date: string | null; direct_cost: string | null; harvested_kg: string | null; sold_kg: string | null; cost_per_kg: string | null }
type BioflocHistory = { feeding_plan_comparison:{basis:string;stocked_fish:string;reference_stocked_fish:string;scale_factor:string;elapsed_weeks_with_feed:number;latest_feed_date:string|null;planned_total_20_weeks_kg:string;weekly:{week:number;planned_feed_kg:string;actual_feed_kg:string;weekly_variance_kg:string;planned_cumulative_kg:string;actual_cumulative_kg:string;protein_percent:number}[]}; production_efficiency_diagnostics:{initial_biomass_kg:string;latest_valid_average_weight_g:string|null;estimated_live_population:string;estimated_live_biomass_kg:string|null;feed_consumed_kg:string;estimated_mortality_biomass_removed_kg:string;mortality_biomass_estimates:{mortality_id:string;date:string|null;fish_count:string;reference_biometry_date:string|null;reference_average_weight_g:string|null;reference_source:string|null;reference_days_difference:number|null;estimated_biomass_removed_kg:string|null;estimate_timing:string}[];estimated_biomass_gain_kg:string|null;apparent_fca:string|null;apparent_fca_status:string;average_daily_gain_g:string|null;elapsed_days_since_stocking:number|null;interpretation:string}; biometry_history:{id:string;measured_at:string;sample_count:string;sample_total_g:string;average_weight_g:string|null;quality_flag:string|null}[]; daily_operational_history:{date:string;feed_kg:string;feed_cost:string;biofloc_input_cost:string;cumulative_feed_cost:string;cumulative_biofloc_input_cost:string;feeding_events:number}[]; totals:{biometry_records:number;feeding_events:number;feed_quantity_kg:string;feed_cost:string;biofloc_input_cost:string;feed_days_with_records:number;feed_date_span_days:number;days_without_feed_record:number;missing_feed_dates:string[];feed_record_coverage_percent:string|null;feed_events_on_multi_event_days:number}; data_quality:{biometry_records_same_day:number;flagged_biometry_records:number;note:string} }
type BioflocProduction = { cycle_code:string; stocked_fish:number; mortality_count:number; harvested_fish:number; estimated_live_population:number; mortality_events:number; latest_biometry:{biometry_id:string;date:string;sample_count:string;sample_total_g:string;average_weight_g:string}|null; estimated_live_biomass_kg:string|null; accumulated_direct_cost:string; estimated_cost_per_live_kg:string|null; biomass_status:string; source_estimated_months:number|null; method_note:string }
type BioflocCostTrace = { cycle_code:string; cost_components:{fingerling_cost:string;feed_cost:string;biofloc_input_cost:string;other_direct_cost:string;tank_cost_unallocated:string}; reconciliation:{source_snapshot_direct_cost:string;traced_inventory_issue_cost:string;difference:string;all_issue_movements:number;unlinked_issue_movements_global:number;cycle_trace_complete:boolean}; harvested_kg:string; sold_kg:string; cost_per_kg:string|null; movement_detail:{reference_type:string;product_name:string;unit:string;movement_count:number;quantity:string;source_cost:string}[] }
type BioflocInventory = { items:{product_id:string;code:string|null;name:string|null;unit:string|null;purchased_quantity:string;purchased_value:string;consumed_quantity:string;consumed_value:string;on_hand_quantity:string;on_hand_value:string}[]; totals:{purchased_value:string;consumed_value:string;on_hand_value:string} }
type BioflocKardex = { items:{source_id:string;product_id:string;product_code:string|null;product_name:string|null;event_date:string|null;movement_type:string;reference_type:string|null;reference_id:string|null;source_cycle_id:string|null;quantity:string|null;unit:string|null;unit_cost:string|null;total_cost:string|null;running_quantity:string;running_value:string}[]; checks:{movement_count:number;unknown_types:number;unlinked_non_purchase:number;purchase_receipts:number}; limit:number }
type BioflocValuation = { method:string; status:string; items:{product_id:string;name:string|null;unit:string|null;quantity:string;value:string;average_unit_cost:string}[]; totals:{purchased_value:string;consumed_value:string;on_hand_value:string}; issues:{movement_id:string;reason:string}[]; note:string }
type BioflocStatus = { connected_configured: boolean; cycles_mirrored: number; cost_snapshots: number; cycles: BioflocCycle[]; source_records: { source_entity: string; total: number; missing_at_source?: number }[]; last_sync: { status: string; started_at: string; finished_at: string | null; records_read: number; records_written: number; error_summary: string | null } | null }

function ProductionTrendCharts({history}:{history:BioflocHistory|null}) {
  const biometric = (history?.biometry_history||[]).filter(x=>x.average_weight_g!==null && !x.quality_flag).slice().sort((a,b)=>new Date(a.measured_at).getTime()-new Date(b.measured_at).getTime())
  const daily = history?.daily_operational_history||[]
  const growthW=720,growthH=220,pad=34
  const weights=biometric.map(x=>Number(x.average_weight_g||0))
  const maxWeight=Math.max(1,...weights)*1.12
  const growthPoints=biometric.map((item,index)=>{
    const x=pad+(biometric.length<2?0:index*(growthW-pad*2)/(biometric.length-1))
    const y=growthH-pad-(Number(item.average_weight_g||0)/maxWeight)*(growthH-pad*2)
    return {x,y,item}
  })
  const growthPath=growthPoints.map((p,index)=>(index?'L':'M')+p.x.toFixed(1)+','+p.y.toFixed(1)).join(' ')
  const costs=daily.filter(x=>Number(x.cumulative_feed_cost||0)+Number(x.cumulative_biofloc_input_cost||0)>0)
  const costW=720,costH=190,costPad=34
  const maxCost=Math.max(1,...costs.map(x=>Number(x.cumulative_feed_cost||0)+Number(x.cumulative_biofloc_input_cost||0)))*1.1
  const costPoints=costs.map((item,index)=>({x:costPad+(costs.length<2?0:index*(costW-costPad*2)/(costs.length-1)),y:costH-costPad-((Number(item.cumulative_feed_cost||0)+Number(item.cumulative_biofloc_input_cost||0))/maxCost)*(costH-costPad*2),item}))
  const costPath=costPoints.map((p,i)=>(i?'L':'M')+p.x.toFixed(1)+','+p.y.toFixed(1)).join(' ')
  return <section className="panel"><div className="panel-heading"><div><h2>Evolución del cultivo</h2><p>Tendencias calculadas a partir de registros reales sincronizados.</p></div><span className="muted-tag">Sin proyecciones</span></div>
    <div className="dashboard-grid">
      <div><h3>Peso promedio por biometría</h3><p className="muted-tag">Se excluyen del trazado mediciones marcadas para revisión; permanecen en la tabla.</p>
        {growthPoints.length>0?<><svg viewBox={'0 0 '+growthW+' '+growthH} role="img" aria-label="Gráfica de peso promedio por biometría" style={{width:'100%',height:'auto',overflow:'visible'}}><line x1={pad} y1={growthH-pad} x2={growthW-pad} y2={growthH-pad} stroke="currentColor" opacity=".2"/><line x1={pad} y1={pad} x2={pad} y2={growthH-pad} stroke="currentColor" opacity=".2"/><path d={growthPath} fill="none" stroke="#23845b" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>{growthPoints.map((p)=><g key={p.item.id}><circle cx={p.x} cy={p.y} r="4.5" fill="#23845b"/><title>{new Date(p.item.measured_at).toLocaleDateString('es-CO',{timeZone:'UTC'})}: {Number(p.item.average_weight_g).toLocaleString('es-CO')} g</title></g>)}</svg><div className="legend"><span>{biometric.length} mediciones válidas</span><b>{Number(biometric[biometric.length-1].average_weight_g).toLocaleString('es-CO')} g último dato válido</b></div></>:<div className="empty-state">No hay suficientes biometrías válidas para graficar.</div>}
      </div>
      <div><h3>Costo operativo acumulado</h3><p className="muted-tag">Alimento e insumos Biofloc consumidos; no incluye alevinos.</p>
        {costPoints.length>0?<><svg viewBox={'0 0 '+costW+' '+costH} role="img" aria-label="Gráfica de costos operativos acumulados" style={{width:'100%',height:'auto',overflow:'visible'}}><line x1={costPad} y1={costH-costPad} x2={costW-costPad} y2={costH-costPad} stroke="currentColor" opacity=".2"/><line x1={costPad} y1={costPad} x2={costPad} y2={costH-costPad} stroke="currentColor" opacity=".2"/><path d={costPath} fill="none" stroke="#b77935" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>{costPoints.map((p)=><g key={p.item.date}><circle cx={p.x} cy={p.y} r="3.5" fill="#b77935"/><title>{p.item.date}: {money.format(Number(p.item.cumulative_feed_cost)+Number(p.item.cumulative_biofloc_input_cost))}</title></g>)}</svg><div className="legend"><span>{costPoints.length} días con consumos</span><b>{money.format(Number(costs[costs.length-1].cumulative_feed_cost)+Number(costs[costs.length-1].cumulative_biofloc_input_cost))} acumulado</b></div></>:<div className="empty-state">No hay consumos valorizados para graficar.</div>}
      </div>
    </div>
  </section>
}

type CycleFinancialView = {
  cycle:{id:string;source_cycle_id:string;cycle_code:string;status:string;stocking_date:string|null;closing_date:string|null;estimated_harvest_date:string|null}
  month:string
  accumulated:{biofloc_direct_cost:string;accounting_posted_cost:string;accounting_cash_paid:string;accounting_posted_revenue:string;accounting_cost_of_sales:string;accounting_production_cost:string;accounting_operating_expenses:string;accounting_gross_profit:string;accounting_gross_margin_percent:number|null;accounting_net_result:string;accounting_net_margin_percent:number|null;accounting_cost_per_kg_sold:string|null;break_even_revenue:string;harvested_kg:string|null;sold_kg:string|null;cost_per_kg:string|null;cost_components:{fingerlings:string;feed:string;biofloc_inputs:string;other_direct:string;tank_unallocated:string};allocated_biofloc_expenses:string;allocated_biofloc_expense_movements:number;cost_snapshot_at:string|null}
  monthly:{biofloc_inventory_consumption:string;biofloc_issue_movements:number;biofloc_source_expenses:string;biofloc_source_expense_movements:number;biofloc_allocated_expenses:string;biofloc_allocated_expense_movements:number;accounting_posted_cost:string;accounting_posted_revenue:string;accounting_net_result:string}
  projected:{status:string;active_cycle_budget_remaining:string;projected_total_cost_at_harvest:string|null;projection_basis:string;budgets:{name:string;period_start:string;period_end:string;planned_amount:string;actual_posted:string;remaining:string}[];budget_coverage_end:string|null;cycle_closing_date:string|null;estimated_harvest_date:string|null;harvest_target_date:string|null;complete_through_harvest:boolean;note:string}
}
function CycleFinancialOverview({token}:{token:string}) {
  const [cycles,setCycles]=useState<BioflocCycle[]>([])
  const [cycleId,setCycleId]=useState('')
  const [month,setMonth]=useState(()=>{const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')})
  const [view,setView]=useState<CycleFinancialView|null>(null)
  const [production,setProduction]=useState<BioflocProduction|null>(null)
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  async function loadCycles(){
    setLoading(true);setError('')
    try{
      const response=await fetch(API_URL+'/integrations/biofloc/status',{headers:{Authorization:'Bearer '+token}})
      const body=await response.json()
      if(!response.ok)throw new Error(body.detail||'No fue posible consultar los ciclos.')
      const available=(body.cycles||[]) as BioflocCycle[]
      setCycles(available)
      const chosen=available.find(x=>String(x.status||'').toUpperCase()==='ACTIVO')||available[0]
      if(chosen)setCycleId(current=>available.some(x=>x.source_cycle_id===current)?current:chosen.source_cycle_id)
      else {setCycleId('');setView(null)}
    }catch(e){setError(e instanceof Error?e.message:'Error consultando ciclos.');setView(null)}
    finally{setLoading(false)}
  }
  async function loadFinancial(id:string,selectedMonth:string){
    if(!id){setView(null);return}
    setLoading(true);setError('')
    try{
      const response=await fetch(API_URL+'/integrations/biofloc/cycles/'+encodeURIComponent(id)+'/financial?month='+selectedMonth,{headers:{Authorization:'Bearer '+token}})
      const body=await response.json()
      if(!response.ok)throw new Error(body.detail||'No fue posible consultar las finanzas del ciclo.')
      setView(body as CycleFinancialView)
      const productionResponse=await fetch(API_URL+'/integrations/biofloc/cycles/'+encodeURIComponent(id)+'/production',{headers:{Authorization:'Bearer '+token}})
      const productionBody=await productionResponse.json()
      if(productionResponse.ok)setProduction(productionBody as BioflocProduction)
      else setProduction(null)
    }catch(e){setError(e instanceof Error?e.message:'Error consultando finanzas del ciclo.');setView(null);setProduction(null)}
    finally{setLoading(false)}
  }
  useEffect(()=>{void loadCycles()},[token])
  useEffect(()=>{if(cycleId)void loadFinancial(cycleId,month)},[cycleId,month,token])
  return <section className="panel cycle-financial-panel">
    <div className="panel-heading"><div><h2>Finanzas del ciclo</h2><p>Consulta separada de costos operativos, movimientos contables y presupuesto.</p></div><span className="muted-tag">Acumulado · mensual · proyectado</span></div>
    <div className="voucher-meta">
      <label>Ciclo productivo<select value={cycleId} onChange={e=>setCycleId(e.target.value)} disabled={loading&&!cycles.length}><option value="">Selecciona un ciclo</option>{cycles.map(c=><option key={c.source_cycle_id} value={c.source_cycle_id}>{c.cycle_code} · {c.status}</option>)}</select></label>
      <label>Mes a consultar<input type="month" value={month} onChange={e=>setMonth(e.target.value)}/></label>
    </div>
    {error&&<div className="login-error account-alert">{error}</div>}
    {loading?<div className="table-empty">Calculando perspectivas financieras…</div>:!view?<div className="empty-state"><b>No hay ciclos disponibles</b><span>Sincroniza Biofloc para consultar la información financiera por ciclo.</span></div>:<>
      <CyclePricingScenarios view={view} liveBiomassKg={production?.estimated_live_biomass_kg||null}/>
      <div className="metric-grid">
        <Metric title="Costo operativo acumulado" value={money.format(Number(view.accumulated.biofloc_direct_cost))} icon={<Package/>} note="Costo directo informado por Biofloc" tone="blue"/>
        <Metric title="Costos contables acumulados" value={money.format(Number(view.accumulated.accounting_posted_cost))} icon={<BookOpen/>} note="Comprobantes contabilizados y vinculados" tone="orange"/>
        <Metric title="Ingresos contabilizados" value={money.format(Number(view.accumulated.accounting_posted_revenue))} icon={<ArrowDownLeft/>} note="Ingresos asociados al ciclo" tone="green"/>
        <Metric title="Resultado neto contable" value={money.format(Number(view.accumulated.accounting_net_result))} icon={<Activity/>} note="Ingresos menos costos contabilizados" tone={Number(view.accumulated.accounting_net_result)>=0?'green':'red'}/>
        <Metric title="Margen neto" value={view.accumulated.accounting_net_margin_percent===null?'No calculable':view.accumulated.accounting_net_margin_percent.toLocaleString('es-CO')+'%'} icon={<ChartNoAxesCombined/>} note="Solo cuando hay ingresos contabilizados" tone="purple"/>
      </div>
      <div className="dashboard-grid">
        <section className="panel">
          <div className="panel-heading"><div><h3>Acumulado desde la siembra</h3><p>{view.cycle.stocking_date||'Fecha de siembra no informada'} · {view.cycle.status}</p></div></div>
          <div className="dashboard-period-summary">
            <div><span>Alevinos</span><b>{money.format(Number(view.accumulated.cost_components.fingerlings))}</b></div>
            <div><span>Alimento</span><b>{money.format(Number(view.accumulated.cost_components.feed))}</b></div>
            <div><span>Insumos Biofloc</span><b>{money.format(Number(view.accumulated.cost_components.biofloc_inputs))}</b></div>
            <div><span>Otros costos directos</span><b>{money.format(Number(view.accumulated.cost_components.other_direct))}</b></div>
            <div><span>Costos de estanque sin asignar</span><b>{money.format(Number(view.accumulated.cost_components.tank_unallocated))}</b></div><div><span>Gastos Biofloc distribuidos a este ciclo</span><b>{money.format(Number(view.accumulated.allocated_biofloc_expenses))}</b><small>{view.accumulated.allocated_biofloc_expense_movements} asignaciones · separado del costo directo y contable</small></div>
            <div><span>Costo de ventas contabilizado</span><b>{money.format(Number(view.accumulated.accounting_cost_of_sales))}</b></div>
            <div><span>Costos de producción contabilizados</span><b>{money.format(Number(view.accumulated.accounting_production_cost))}</b></div>
            <div><span>Gastos operativos contabilizados</span><b>{money.format(Number(view.accumulated.accounting_operating_expenses))}</b></div>
            <div><span>Salidas de caja y bancos vinculadas al ciclo</span><b>{money.format(Number(view.accumulated.accounting_cash_paid))}</b><small>Pagos contabilizados; no equivale al costo causado</small></div>
            <div><span>Utilidad bruta contable</span><b>{money.format(Number(view.accumulated.accounting_gross_profit))}</b></div>
            <div><span>Margen bruto contable</span><b>{view.accumulated.accounting_gross_margin_percent===null?'No calculable':view.accumulated.accounting_gross_margin_percent.toLocaleString('es-CO')+'%'}</b></div>
          </div>
          <p className="cash-note">Cosechado: {view.accumulated.harvested_kg===null?'Sin dato':Number(view.accumulated.harvested_kg).toLocaleString('es-CO')+' kg'} · Vendido: {view.accumulated.sold_kg===null?'Sin dato':Number(view.accumulated.sold_kg).toLocaleString('es-CO')+' kg'} · Costo/kg Biofloc: {view.accumulated.cost_per_kg===null?'No calculable':money.format(Number(view.accumulated.cost_per_kg))} · Costo de ventas contable/kg vendido: {view.accumulated.accounting_cost_per_kg_sold===null?'No calculable':money.format(Number(view.accumulated.accounting_cost_per_kg_sold))} · Ingreso de equilibrio contable: {money.format(Number(view.accumulated.break_even_revenue))}</p>
        </section>
        <section className="panel">
          <div className="panel-heading"><div><h3>Mes seleccionado</h3><p>{view.month}</p></div></div>
          <div className="dashboard-period-summary">
            <div><span>Consumo de inventario Biofloc</span><b>{money.format(Number(view.monthly.biofloc_inventory_consumption))}</b></div>
            <div><span>Movimientos de consumo</span><b>{view.monthly.biofloc_issue_movements}</b></div><div><span>Gastos reportados por Biofloc</span><b>{money.format(Number(view.monthly.biofloc_source_expenses))}</b></div><div><span>Registros de gastos</span><b>{view.monthly.biofloc_source_expense_movements}</b></div><div><span>Gastos Biofloc distribuidos al ciclo</span><b>{money.format(Number(view.monthly.biofloc_allocated_expenses))}</b><small>{view.monthly.biofloc_allocated_expense_movements} asignaciones</small></div>
            <div><span>Costos contabilizados</span><b>{money.format(Number(view.monthly.accounting_posted_cost))}</b></div>
            <div><span>Ingresos contabilizados</span><b>{money.format(Number(view.monthly.accounting_posted_revenue))}</b></div><div><span>Resultado contable del mes</span><b>{money.format(Number(view.monthly.accounting_net_result))}</b></div>
          </div>
        </section>
      </div>
      <section className="panel">
        <div className="panel-heading"><div><h3>Proyección hasta cosecha</h3><p>Presupuesto activo asignado directamente a este ciclo.</p></div><span className="muted-tag">{view.projected.status==='BUDGET_AVAILABLE'?'Con presupuesto':'Sin presupuesto'}</span></div>
        <div className="dashboard-period-summary">
          <div><span>Presupuesto futuro disponible</span><b>{money.format(Number(view.projected.active_cycle_budget_remaining))}</b></div><div><span>Costo total proyectado a cosecha</span><b>{view.projected.projected_total_cost_at_harvest===null?'No calculable: cobertura incompleta':money.format(Number(view.projected.projected_total_cost_at_harvest))}</b></div>
          <div><span>Cobertura del presupuesto hasta</span><b>{view.projected.budget_coverage_end||'Sin cobertura'}</b></div>
          <div><span>Fecha objetivo usada para proyección</span><b>{view.projected.harvest_target_date||'Sin fecha de cosecha'}</b></div>
          <div><span>Fecha estimada informada por BIOFLOC</span><b>{view.projected.estimated_harvest_date||'Sin estimación'}</b></div>
          <div><span>Fecha de cierre real</span><b>{view.projected.cycle_closing_date||'Pendiente'}</b></div>
          <div><span>Cobertura presupuestal hasta cosecha</span><b>{view.projected.complete_through_harvest?'Completa':'Incompleta'}</b></div>
        </div>
        {!view.projected.budgets.length?<div className="empty-state"><b>No hay presupuesto activo para este ciclo.</b><span>Registra un presupuesto y asigna sus rubros al ciclo en el módulo Presupuestos. No se estiman gastos futuros sin una base aprobada.</span></div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Presupuesto</th><th>Periodo</th><th>Planeado</th><th>Ejecutado contable</th><th>Saldo</th></tr></thead><tbody>{view.projected.budgets.map((b,i)=><tr key={b.name+i}><td>{b.name}</td><td>{b.period_start} – {b.period_end}</td><td>{money.format(Number(b.planned_amount))}</td><td>{money.format(Number(b.actual_posted))}</td><td>{money.format(Number(b.remaining))}</td></tr>)}</tbody></table></div>}
        <p className="cash-note">{view.projected.note} {view.projected.projection_basis}</p>
      </section>
    </>}
  </section>
}


function CyclePricingScenarios({view,liveBiomassKg}:{view:CycleFinancialView;liveBiomassKg:string|null}) {
  const [plannedKg,setPlannedKg]=useState(view.accumulated.harvested_kg||liveBiomassKg||'')
  const [price,setPrice]=useState('10000')
  useEffect(()=>setPlannedKg(view.accumulated.harvested_kg||liveBiomassKg||''),[view.cycle.source_cycle_id,view.accumulated.harvested_kg,liveBiomassKg])
  const kg=Math.max(0,Number(plannedKg)||0)
  const operationalCost=Number(view.accumulated.biofloc_direct_cost||0)+Number(view.accumulated.allocated_biofloc_expenses||0)
  const remaining=Number(view.projected.active_cycle_budget_remaining||0)
  const hasFutureCoverage=Boolean(view.projected.complete_through_harvest)
  const estimatedTotal=operationalCost+(hasFutureCoverage?remaining:0)
  const salePrice=Math.max(0,Number(price)||0)
  const revenue=kg*salePrice
  const profit=revenue-estimatedTotal
  const breakEven=kg>0?estimatedTotal/kg:null
  const roi=estimatedTotal>0?profit/estimatedTotal*100:null
  const prices=[9000,10000,11000,12000]
  return <section className="panel">
    <div className="panel-heading"><div><h2>Rentabilidad y simulador de precios</h2><p>Escenarios gerenciales calculados con costo operativo Biofloc y gastos distribuidos. No se mezclan con asientos contables.</p></div><span className="muted-tag">Simulación · COP</span></div>
    <div className="voucher-meta">
      <label>Kilogramos que planeas vender<input type="number" min="0" step="0.01" value={plannedKg} onChange={e=>setPlannedKg(e.target.value)} placeholder="Ingresa kg esperados"/></label>
      <label>Precio de venta por kg<input type="number" min="0" step="1" value={price} onChange={e=>setPrice(e.target.value)}/></label>
    </div>
    <div className="metric-grid">
      <Metric title="Costo operativo considerado" value={money.format(estimatedTotal)} icon={<Package/>} note={hasFutureCoverage?'Costo Biofloc + presupuesto futuro disponible':'Costo Biofloc + gastos distribuidos; proyección futura no cubierta'} tone="blue"/>
      <Metric title="Precio de equilibrio" value={breakEven===null?'Ingresa kg':money.format(breakEven)} icon={<ChartNoAxesCombined/>} note="Precio mínimo por kg para cubrir el costo considerado" tone="orange"/>
      <Metric title="Ingreso simulado" value={kg>0?money.format(revenue):'Ingresa kg'} icon={<ArrowDownLeft/>} note="Kg planeados × precio seleccionado" tone="green"/>
      <Metric title="Utilidad simulada" value={kg>0?money.format(profit):'Ingresa kg'} icon={<Activity/>} note="Ingreso menos costo considerado" tone={profit>=0?'green':'red'}/>
      <Metric title="Margen simulado" value={kg>0&&revenue>0?(profit/revenue*100).toLocaleString('es-CO',{maximumFractionDigits:2})+'%':'No calculable'} icon={<ChartNoAxesCombined/>} note="Utilidad simulada ÷ ingreso" tone="purple"/>
      <Metric title="Rentabilidad sobre costo" value={roi===null?'No calculable':roi.toLocaleString('es-CO',{maximumFractionDigits:2})+'%'} icon={<Activity/>} note="Utilidad simulada ÷ costo considerado" tone="blue"/>
    </div>
    <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Precio COP/kg</th><th>Ingreso estimado</th><th>Utilidad / pérdida</th><th>Margen</th><th>Punto de equilibrio</th></tr></thead><tbody>{prices.map(p=>{const sales=kg*p,net=sales-estimatedTotal;return <tr key={p}><td>{money.format(p)}</td><td>{kg>0?money.format(sales):'Ingresa kg'}</td><td>{kg>0?money.format(net):'—'}</td><td>{kg>0&&sales>0?(net/sales*100).toLocaleString('es-CO',{maximumFractionDigits:2})+'%':'—'}</td><td>{breakEven===null?'—':breakEven<=p?'Alcanzado':'No alcanzado'}</td></tr>})}</tbody></table></div>
    <p className="cash-note">El volumen se precarga con biomasa viva estimada cuando no hay kg cosechados; es una referencia editable, no una venta confirmada. El punto de equilibrio en kg se calcula como costo considerado ÷ precio seleccionado: {kg>0&&salePrice>0?Math.ceil(estimatedTotal/salePrice).toLocaleString('es-CO')+' kg':'ingresa kg y precio'}. La simulación no es una venta contabilizada ni una utilidad realizada. El costo futuro solo se incorpora cuando el presupuesto activo cubre continuamente hasta la cosecha.</p>
  </section>
}

type CycleComparisonRow={cycle_code:string;status:string;stocking_date:string|null;closing_date:string|null;biofloc_direct_cost:string|null;harvested_kg:string|null;sold_kg:string|null;biofloc_cost_per_kg:string|null;accounting_posted_cost:string;accounting_posted_revenue:string;accounting_gross_profit:string;accounting_net_result:string;accounting_net_margin_percent:number|null;accounting_cost_per_kg_sold:string|null}
function CycleComparison({token}:{token:string}){
 const [rows,setRows]=useState<CycleComparisonRow[]>([])
 const [loading,setLoading]=useState(true)
 const [error,setError]=useState('')
 useEffect(()=>{
  let cancelled=false
  async function load(){
   setLoading(true);setError('')
   try{
    const response=await fetch(API_URL+'/integrations/biofloc/cycles/comparison',{headers:{Authorization:'Bearer '+token}})
    const body=await response.json()
    if(!response.ok)throw new Error(body.detail||'No se pudo comparar los ciclos.')
    if(!cancelled)setRows(body.cycles||[])
   }catch(e){if(!cancelled)setError(e instanceof Error?e.message:'Error comparando ciclos.')}
   finally{if(!cancelled)setLoading(false)}
  }
  void load()
  return ()=>{cancelled=true}
 },[token])
 return <section className="panel"><div className="panel-heading"><div><h2>Comparativo histórico de ciclos</h2><p>Costos operativos espejo y resultados contables por ciclo, sin sumarlos entre sí.</p></div></div>{error&&<div className="login-error account-alert">{error}</div>}{loading?<div className="table-empty">Comparando ciclos…</div>:!rows.length?<div className="empty-state"><b>No hay ciclos para comparar</b><span>Sincroniza BIOFLOC ERP para construir el historial productivo.</span></div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Ciclo</th><th>Estado</th><th>Costo Biofloc</th><th>Kg cosechados</th><th>Kg vendidos</th><th>Costo Biofloc/kg</th><th>Costo contable</th><th>Ingresos</th><th>Resultado neto</th><th>Margen neto</th></tr></thead><tbody>{rows.map(row=><tr key={row.cycle_code}><td>{row.cycle_code}</td><td>{row.status}</td><td>{money.format(Number(row.biofloc_direct_cost||0))}</td><td>{row.harvested_kg??'—'}</td><td>{row.sold_kg??'—'}</td><td>{row.biofloc_cost_per_kg===null?'—':money.format(Number(row.biofloc_cost_per_kg))}</td><td>{money.format(Number(row.accounting_posted_cost))}</td><td>{money.format(Number(row.accounting_posted_revenue))}</td><td>{money.format(Number(row.accounting_net_result))}</td><td>{row.accounting_net_margin_percent===null?'—':row.accounting_net_margin_percent.toLocaleString('es-CO')+'%'}</td></tr>)}</tbody></table></div>}</section>
}

function ProductionCostsPage({token}:{token:string}) {
  return <>
    <div className="page-heading">
      <div><div className="eyebrow">FINANZAS · PRODUCCIÓN</div><h1>Costos de producción</h1><p>Analiza el costo real informado por Biofloc, los costos contabilizados en AquaConta y el presupuesto del ciclo sin mezclarlos ni duplicarlos.</p></div>
    </div>
    <div className="notice"><Package size={17}/><span>Los costos operativos de Biofloc son datos espejo. Los costos contables provienen exclusivamente de comprobantes contabilizados en AquaConta. Las diferencias se muestran para conciliación; no se generan asientos automáticos.</span></div>
    <CycleFinancialOverview token={token}/>
    <CycleComparison token={token}/>
  </>
}

function BioflocIntegrationPage({token}:{token:string}) {
  const [data,setData]=useState<BioflocStatus|null>(null)
  const [inventory,setInventory]=useState<BioflocInventory|null>(null)
  const [kardex,setKardex]=useState<BioflocKardex|null>(null)
  const [valuation,setValuation]=useState<BioflocValuation|null>(null)
  const [costTrace,setCostTrace]=useState<BioflocCostTrace|null>(null)
  const [production,setProduction]=useState<BioflocProduction|null>(null)
  const [history,setHistory]=useState<BioflocHistory|null>(null)
  const [loading,setLoading]=useState(true)
  const [syncing,setSyncing]=useState(false)
  const [error,setError]=useState('')
  const [message,setMessage]=useState('')
  async function load(){
    setLoading(true);setError('')
    try{
      const response=await fetch(API_URL+'/integrations/biofloc/status',{headers:{Authorization:'Bearer '+token}})
      const result=await response.json()
      if(!response.ok)throw new Error(result.detail||'No se pudo consultar la integración.')
      setData(result as BioflocStatus)
      const availableCycles=(result as BioflocStatus).cycles||[]
      const firstCycle=availableCycles.find(c=>String(c.status||'').toUpperCase()==='ACTIVO')||availableCycles[0]
      if(firstCycle){const cr=await fetch(API_URL+'/integrations/biofloc/cycles/'+firstCycle.source_cycle_id+'/cost-trace',{headers:{Authorization:'Bearer '+token}});const cv=await cr.json();if(!cr.ok)throw new Error(cv.detail||'No se pudo consultar la trazabilidad de costos.');setCostTrace(cv as BioflocCostTrace)}else setCostTrace(null)
      if(firstCycle){const pr=await fetch(API_URL+'/integrations/biofloc/cycles/'+firstCycle.source_cycle_id+'/production',{headers:{Authorization:'Bearer '+token}});const pv=await pr.json();if(!pr.ok)throw new Error(pv.detail||'No se pudo consultar biomasa y población.');setProduction(pv as BioflocProduction)}else setProduction(null)
      if(firstCycle){const hr=await fetch(API_URL+'/integrations/biofloc/cycles/'+firstCycle.source_cycle_id+'/history',{headers:{Authorization:'Bearer '+token}});const hv=await hr.json();if(!hr.ok)throw new Error(hv.detail||'No se pudo consultar el historial productivo.');setHistory(hv as BioflocHistory)}else setHistory(null)
      const ir=await fetch(API_URL+'/integrations/biofloc/inventory',{headers:{Authorization:'Bearer '+token}})
      const iv=await ir.json()
      if(!ir.ok)throw new Error(iv.detail||'No se pudo consultar el inventario.')
      setInventory(iv as BioflocInventory)
      const kr=await fetch(API_URL+'/integrations/biofloc/inventory/kardex?limit=100',{headers:{Authorization:'Bearer '+token}})
      const kv=await kr.json()
      if(!kr.ok)throw new Error(kv.detail||'No se pudo consultar el kardex.')
      setKardex(kv as BioflocKardex)
      const vr=await fetch(API_URL+'/integrations/biofloc/inventory/valuation',{headers:{Authorization:'Bearer '+token}})
      const vv=await vr.json()
      if(!vr.ok)throw new Error(vv.detail||'No se pudo calcular la valoración.')
      setValuation(vv as BioflocValuation)
    }catch(err){setError(err instanceof Error?err.message:'Error de conexión.')}
    finally{setLoading(false)}
  }
  async function synchronize(){
    setSyncing(true);setError('');setMessage('')
    try{
      const response=await fetch(API_URL+'/integrations/biofloc/sync',{method:'POST',headers:{Authorization:'Bearer '+token}})
      const result=await response.json()
      if(!response.ok)throw new Error(result.detail||'La sincronización no se completó.')
      setMessage(result.message||'Sincronización completada.')
      await load()
    }catch(err){setError(err instanceof Error?err.message:'Error de sincronización.')}
    finally{setSyncing(false)}
  }
  useEffect(()=>{void load()},[token])
  return <>
    <div className="page-heading"><div><div className="eyebrow">INTEGRACIÓN OPERATIVA</div><h1>Ciclos productivos</h1><p>Consulta lotes, cosechas y costos operativos sincronizados desde Biofloc ERP.</p></div><button className="login-submit" onClick={()=>void synchronize()} disabled={syncing||loading||!data?.connected_configured}>{syncing?'Sincronizando…':'Sincronizar Biofloc'}</button></div>
    {error&&<div className="login-error account-alert">{error}</div>}
    {message&&<div className="notice"><ShieldCheck size={17}/><span>{message}</span></div>}
    {loading?<div className="panel table-empty">Consultando estado de la integración…</div>:<>
      <div className="notice"><Activity size={17}/><span><b>{data?.connected_configured?'Conexión configurada':'Falta configuración'}</b> · Los datos se importan en modo espejo. Esta sincronización no crea comprobantes contables ni modifica Biofloc.</span></div>
      {data?.last_sync?.status==='FAILED'&&data.last_sync.error_summary&&<div className="login-error account-alert">La última sincronización falló: {data.last_sync.error_summary}</div>}
      {(data?.source_records||[]).some(row=>Number(row.missing_at_source||0)>0)&&<div className="login-error account-alert">Hay registros que ya no aparecen en el origen. Se conservan en AquaConta para proteger la trazabilidad histórica; revisa los elementos marcados antes de tomar decisiones financieras.</div>}
      {data?.last_sync&&<p className="muted-tag">Última ejecución: {data.last_sync.records_read} registros leídos · {data.last_sync.records_written} registros escritos · Inicio {new Date(data.last_sync.started_at).toLocaleString('es-CO')} · {data.last_sync.finished_at?'Fin '+new Date(data.last_sync.finished_at).toLocaleString('es-CO'):'En curso'}.</p>}
      <section className="metric-grid">
        <Metric title="Ciclos sincronizados" value={String(data?.cycles_mirrored??0)} icon={<Fish/>} note="Lotes operativos de Biofloc" tone="green"/>
        <Metric title="Resúmenes de costos" value={String(data?.cost_snapshots??0)} icon={<Package/>} note="Costos reportados por lote" tone="blue"/>
        <Metric title="Recursos espejados" value={String(data?.source_records?.length??0)} icon={<Activity/>} note="Tipos de datos sincronizados" tone="purple"/>
        <Metric title="Última ejecución" value={data?.last_sync?.status||'Sin ejecutar'} icon={<ChartNoAxesCombined/>} note={data?.last_sync?.finished_at?new Date(data.last_sync.finished_at).toLocaleString('es-CO'):'No hay sincronizaciones'} tone="orange"/>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Lotes y costos por ciclo</h2><p>El costo por kg se muestra únicamente cuando Biofloc lo reporta.</p></div><button className="text-button" onClick={()=>void load()}>Actualizar ↻</button></div>
        {!data?.cycles?.length?<div className="table-empty"><div className="empty-icon small"><Fish size={19}/></div><span>No hay ciclos espejados todavía. Ejecuta la sincronización para importar los lotes.</span></div>:
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Lote</th><th>Estanque</th><th>Estado</th><th>Siembra</th><th>Costo directo</th><th>Cosechado</th><th>Costo / kg</th></tr></thead><tbody>{data.cycles.map(c=><tr key={c.source_cycle_id}><td>{c.cycle_code}</td><td>{c.source_tank_id||'—'}</td><td>{c.status}</td><td>{c.stocking_date||'—'}</td><td>{c.direct_cost?money.format(Number(c.direct_cost)):'—'}</td><td>{c.harvested_kg?(Number(c.harvested_kg).toLocaleString('es-CO')+' kg'):'—'}</td><td>{c.cost_per_kg?money.format(Number(c.cost_per_kg)):'Pendiente'}</td></tr>)}</tbody></table></div>}
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Producción en proceso</h2><p>Población y biomasa estimadas a partir de siembra, mortalidades y última biometría real de Biofloc.</p></div><span className="muted-tag">{production?.biomass_status==='ESTIMATED'?'Estimación operativa':'Sin biometría'}</span></div>
        <div className="metric-grid">
          <Metric title="Peces sembrados" value={Number(production?.stocked_fish||0).toLocaleString('es-CO')} icon={<Fish/>} note="Registro de siembra" tone="blue"/>
          <Metric title="Mortalidad acumulada" value={Number(production?.mortality_count||0).toLocaleString('es-CO')} icon={<Activity/>} note={String(production?.mortality_events||0)+' eventos registrados'} tone="orange"/>
          <Metric title="Población viva estimada" value={Number(production?.estimated_live_population||0).toLocaleString('es-CO')} icon={<Fish/>} note="Siembra menos mortalidad y cosecha" tone="green"/>
          <Metric title="Biomasa viva estimada" value={production?.estimated_live_biomass_kg!==null&&production?.estimated_live_biomass_kg!==undefined?Number(production.estimated_live_biomass_kg).toLocaleString('es-CO',{maximumFractionDigits:2})+' kg':'Pendiente'} icon={<Package/>} note="Población × peso promedio" tone="purple"/>
          <Metric title="Costo por kg vivo (estimado)" value={production?.estimated_cost_per_live_kg?money.format(Number(production.estimated_cost_per_live_kg)):'Pendiente'} icon={<Activity/>} note="Costo acumulado ÷ biomasa viva" tone="orange"/>
        </div>
        <div className="notice"><Activity size={17}/><span>Última biometría: {production?.latest_biometry?.date?new Date(production.latest_biometry.date).toLocaleString('es-CO'):'Sin registros'} · Peso promedio: {production?.latest_biometry?Number(production.latest_biometry.average_weight_g).toLocaleString('es-CO',{maximumFractionDigits:2})+' g':'—'} · Muestra: {production?.latest_biometry?.sample_count||'—'} peces.</span></div>
        {production?.source_estimated_months!==null&&production?.source_estimated_months!==undefined&&production.source_estimated_months!==6&&<div className="login-error account-alert">Diferencia de configuración: Biofloc reporta un ciclo estimado de {production.source_estimated_months} meses, mientras el estándar de referencia de AquaConta es de 6 meses calendario. Se conserva el dato de Biofloc y se prioriza la fecha estimada de cosecha del sistema fuente.</div>}
        <p className="muted-tag">Costo directo acumulado: {money.format(Number(production?.accumulated_direct_cost||0))}. El costo por kg vivo es un indicador provisional de gestión; no equivale al costo definitivo por kg cosechado. La biomasa es una estimación técnica, no una cosecha ni inventario contable definitivo. {production?.method_note||''}</p>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Indicadores de eficiencia productiva</h2><p>Diagnósticos calculados con biometría, siembra, mortalidad y alimentación registrada.</p></div><span className="muted-tag">Estimaciones</span></div>
        <div className="metric-grid">
          <Metric title="Ganancia diaria promedio" value={history?.production_efficiency_diagnostics.average_daily_gain_g!==null&&history?.production_efficiency_diagnostics.average_daily_gain_g!==undefined?Number(history.production_efficiency_diagnostics.average_daily_gain_g).toLocaleString('es-CO',{maximumFractionDigits:2})+' g/día':'Pendiente'} icon={<Activity/>} note="Desde peso inicial de siembra" tone="green"/>
          <Metric title="FCA aparente" value={history?.production_efficiency_diagnostics.apparent_fca!==null&&history?.production_efficiency_diagnostics.apparent_fca!==undefined?Number(history.production_efficiency_diagnostics.apparent_fca).toLocaleString('es-CO',{maximumFractionDigits:3}):'Pendiente'} icon={<Package/>} note={history?.production_efficiency_diagnostics.apparent_fca_status==='INCOMPLETE_FEED_RECORDS'?'Incompleta: hay días sin registro de alimento':'Indicador preliminar, no FCA definitiva'} tone="orange"/>
          <Metric title="Ganancia estimada de biomasa" value={history?.production_efficiency_diagnostics.estimated_biomass_gain_kg!==null&&history?.production_efficiency_diagnostics.estimated_biomass_gain_kg!==undefined?Number(history.production_efficiency_diagnostics.estimated_biomass_gain_kg).toLocaleString('es-CO',{maximumFractionDigits:2})+' kg':'Pendiente'} icon={<Fish/>} note="Biomasa viva + retirada estimada + cosecha − biomasa inicial" tone="blue"/>
          <Metric title="Supervivencia estimada" value={production?.stocked_fish?((Number(production.estimated_live_population||0)/Number(production.stocked_fish))*100).toLocaleString('es-CO',{maximumFractionDigits:2})+'%':'Pendiente'} icon={<Fish/>} note="Población viva estimada ÷ siembra" tone="green"/>
          <Metric title="Biomasa viva estimada" value={history?.production_efficiency_diagnostics.estimated_live_biomass_kg!==null&&history?.production_efficiency_diagnostics.estimated_live_biomass_kg!==undefined?Number(history.production_efficiency_diagnostics.estimated_live_biomass_kg).toLocaleString('es-CO',{maximumFractionDigits:2})+' kg':'Pendiente'} icon={<Package/>} note="Población estimada × último peso válido" tone="purple"/>
          <Metric title="Alimento suministrado" value={history?.production_efficiency_diagnostics.feed_consumed_kg!==null&&history?.production_efficiency_diagnostics.feed_consumed_kg!==undefined?Number(history.production_efficiency_diagnostics.feed_consumed_kg).toLocaleString('es-CO',{maximumFractionDigits:3})+' kg':'Pendiente'} icon={<Activity/>} note="Suma de registros de alimentación" tone="orange"/>
          <Metric title="Biomasa retirada estimada por mortalidad" value={history?.production_efficiency_diagnostics.estimated_mortality_biomass_removed_kg!==undefined?Number(history.production_efficiency_diagnostics.estimated_mortality_biomass_removed_kg).toLocaleString('es-CO',{maximumFractionDigits:4})+' kg':'Pendiente'} icon={<Activity/>} note="Estimación basada en biometrías cercanas" tone="orange"/>
        </div>
        {(history?.production_efficiency_diagnostics.mortality_biomass_estimates?.length||0)>0&&<div className="table-wrap"><h3>Detalle de biomasa retirada estimada por mortalidad</h3><table><thead><tr><th>Fecha mortalidad</th><th>Peces</th><th>Fecha de referencia</th><th>Peso promedio</th><th>Biomasa estimada</th><th>Referencia</th></tr></thead><tbody>{(history?.production_efficiency_diagnostics.mortality_biomass_estimates||[]).map(item=><tr key={item.mortality_id}><td>{item.date?new Date(item.date+'T12:00:00').toLocaleDateString('es-CO'):'—'}</td><td>{Number(item.fish_count).toLocaleString('es-CO')}</td><td>{item.reference_biometry_date?new Date(item.reference_biometry_date+'T12:00:00').toLocaleDateString('es-CO'):'Sin biometría'}</td><td>{item.reference_average_weight_g!==null?Number(item.reference_average_weight_g).toLocaleString('es-CO',{maximumFractionDigits:3})+' g':'—'}</td><td>{item.estimated_biomass_removed_kg!==null?Number(item.estimated_biomass_removed_kg).toLocaleString('es-CO',{maximumFractionDigits:4})+' kg':'No calculable'}</td><td>{item.reference_source==='PESO_INICIAL_LOTE'?'Peso inicial del lote':item.estimate_timing==='POSTERIOR'?'Biometría posterior (retrospectiva)':item.estimate_timing==='ANTERIOR_OR_SAME'?'Biometría anterior/contemporánea':'Sin referencia'}{item.reference_days_difference!==null&&item.reference_days_difference!==undefined?` · ${item.reference_days_difference} día(s)`:''}</td></tr>)}</tbody></table></div>}
        {history?.totals&&<div className="notice"><Activity size={17}/><span>Alimentación registrada: {history.totals.feed_days_with_records} de {history.totals.feed_date_span_days} días observados ({history.totals.feed_record_coverage_percent??'—'}%). Días sin registro: {history.totals.missing_feed_dates.length?history.totals.missing_feed_dates.map(day=>new Date(day+'T12:00:00').toLocaleDateString('es-CO')).join(', '):'ninguno'}. Los días sin registro no prueban que no se haya alimentado; requieren contraste con la bitácora operativa.</span></div>}
        <p className="muted-tag">{history?.production_efficiency_diagnostics.interpretation||'Indicadores pendientes de datos suficientes.'}</p>
      </section>
      <ProductionTrendCharts history={history}/>
      <section className="panel"><div className="panel-heading"><div><h2>Alimentación real frente al programa de referencia</h2><p>Comparación semanal desde la siembra, ajustada proporcionalmente a la población inicial.</p></div><span className="muted-tag">20 semanas · referencia</span></div>
        <div className="metric-grid">
          <Metric title="Población sembrada" value={Number(history?.feeding_plan_comparison.stocked_fish||0).toLocaleString('es-CO')} icon={<Fish/>} note="Lote actual" tone="blue"/>
          <Metric title="Programa total de referencia" value={Number(history?.feeding_plan_comparison.planned_total_20_weeks_kg||0).toLocaleString('es-CO',{maximumFractionDigits:1})+' kg'} icon={<Package/>} note="Escalado desde 2.570 peces" tone="green"/>
          <Metric title="Semanas con registros" value={String(history?.feeding_plan_comparison.elapsed_weeks_with_feed||0)} icon={<Activity/>} note="No implica continuidad diaria" tone="orange"/>
        </div>
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Semana</th><th>Proteína ref.</th><th>Plan alimento</th><th>Real alimento</th><th>Desviación</th><th>Plan acum.</th><th>Real acum.</th></tr></thead><tbody>{(history?.feeding_plan_comparison.weekly||[]).map(item=><tr key={item.week}><td>{item.week}</td><td>{item.protein_percent}%</td><td>{Number(item.planned_feed_kg).toLocaleString('es-CO',{maximumFractionDigits:2})} kg</td><td>{Number(item.actual_feed_kg).toLocaleString('es-CO',{maximumFractionDigits:2})} kg</td><td>{Number(item.weekly_variance_kg).toLocaleString('es-CO',{maximumFractionDigits:2})} kg</td><td>{Number(item.planned_cumulative_kg).toLocaleString('es-CO',{maximumFractionDigits:2})} kg</td><td>{Number(item.actual_cumulative_kg).toLocaleString('es-CO',{maximumFractionDigits:2})} kg</td></tr>)}</tbody></table></div>
        <p className="muted-tag">{history?.feeding_plan_comparison.basis||'Programa de referencia pendiente.'} El plan es una guía de comparación, no una dosis automática ni una recomendación de suministro. Debe validarse contra biomasa, temperatura, oxígeno disuelto y apetito observado.</p>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Historial de crecimiento y operación</h2><p>Mediciones biométricas y consumo de alimento registrados en Biofloc.</p></div><span className="muted-tag">{history?.totals.biometry_records||0} biometrías</span></div>
        <div className="metric-grid">
          <Metric title="Muestras biométricas" value={String(history?.totals.biometry_records||0)} icon={<Activity/>} note="Registros originales" tone="blue"/>
          <Metric title="Eventos de alimentación" value={String(history?.totals.feeding_events||0)} icon={<Fish/>} note="Registros sincronizados" tone="green"/>
          <Metric title="Alimento suministrado" value={Number(history?.totals.feed_quantity_kg||0).toLocaleString('es-CO',{maximumFractionDigits:2})+' kg'} icon={<Package/>} note="Suma de alimentaciones" tone="orange"/>
          <Metric title="Costo de alimentación" value={money.format(Number(history?.totals.feed_cost||0))} icon={<Activity/>} note="Solo salidas vinculadas a alimentación" tone="purple"/>
          <Metric title="Costo insumos Biofloc" value={money.format(Number(history?.totals.biofloc_input_cost||0))} icon={<Package/>} note="Acondicionamiento y aplicaciones" tone="orange"/>
        </div>
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Fecha biometría</th><th>Peso promedio</th><th>Muestra</th><th>Peso total muestra</th></tr></thead><tbody>{(history?.biometry_history||[]).slice().reverse().map(item=><tr key={item.id}><td>{item.measured_at?new Date(item.measured_at).toLocaleDateString('es-CO',{timeZone:'UTC'}):'—'}</td><td>{item.average_weight_g!==null?Number(item.average_weight_g).toLocaleString('es-CO',{maximumFractionDigits:2})+' g':'—'}</td><td>{Number(item.sample_count).toLocaleString('es-CO')}</td><td>{Number(item.sample_total_g).toLocaleString('es-CO',{maximumFractionDigits:2})+' g'}{item.quality_flag&&<span className="muted-tag"> · Revisar posible error</span>}</td></tr>)}</tbody></table></div>
        <div className="panel-heading"><div><h3>Alimentación por día</h3><p>Cantidades realmente registradas; no son proyecciones.</p></div></div>
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Fecha</th><th>Eventos</th><th>Alimento</th><th>Costo alimento</th><th>Costo insumos Biofloc</th></tr></thead><tbody>{(history?.daily_operational_history||[]).filter(x=>Number(x.feed_kg)>0).slice().reverse().slice(0,20).map(item=><tr key={item.date}><td>{new Date(item.date+'T12:00:00Z').toLocaleDateString('es-CO',{timeZone:'UTC'})}</td><td>{item.feeding_events}</td><td>{Number(item.feed_kg).toLocaleString('es-CO',{maximumFractionDigits:2})} kg</td><td>{money.format(Number(item.feed_cost||0))}</td><td>{money.format(Number(item.biofloc_input_cost||0))}</td></tr>)}</tbody></table></div>
        {(history?.totals.days_without_feed_record||0)>0&&<div className="login-error account-alert">Hay {history?.totals.days_without_feed_record} días sin registro de alimentación dentro del periodo observado ({history?.totals.feed_days_with_records} días con registros de {history?.totals.feed_date_span_days}). Verifica si fueron días sin suministro o registros pendientes; no se completan automáticamente.</div>}
        {(history?.data_quality.flagged_biometry_records||0)>0&&<div className="login-error account-alert">{history?.data_quality.flagged_biometry_records} biometría(s) marcada(s) por posible error de digitación. Se conservan en el historial original, pero se excluyen de los indicadores productivos y de las estimaciones de biomasa retirada por mortalidad. Corrige o confirma el dato en Biofloc ERP y vuelve a sincronizar.</div>}
        {(history?.data_quality.biometry_records_same_day||0)>0&&<div className="login-error account-alert">Hay {history?.data_quality.biometry_records_same_day} biometrías adicionales en fechas que tienen más de una medición. Se conservan separadas para no ocultar registros.</div>}
        <p className="muted-tag">El historial muestra registros fuente sin promediar mediciones repetidas ni inventar valores faltantes. Las diferencias de pesaje deben validarse antes de usarse en proyecciones.</p>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Costos trazables por ciclo</h2><p>Consumos reales agrupados por su referencia operativa en Biofloc.</p></div><span className="muted-tag">{costTrace?.reconciliation.cycle_trace_complete?'Conciliado':'Pendiente de revisión'}</span></div>
        <div className="metric-grid">
          <Metric title="Alevinos" value={money.format(Number(costTrace?.cost_components.fingerling_cost||0))} icon={<Fish/>} note="Siembra" tone="blue"/>
          <Metric title="Alimentación" value={money.format(Number(costTrace?.cost_components.feed_cost||0))} icon={<Activity/>} note="Alimento consumido" tone="orange"/>
          <Metric title="Insumos Biofloc" value={money.format(Number(costTrace?.cost_components.biofloc_input_cost||0))} icon={<Package/>} note="Acondicionamiento y aplicaciones" tone="green"/>
        </div>
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Referencia</th><th>Producto</th><th>Movimientos</th><th>Cantidad</th><th>Costo</th></tr></thead><tbody>{(costTrace?.movement_detail||[]).map((item,index)=><tr key={item.reference_type+'-'+item.product_name+'-'+index}><td>{item.reference_type}</td><td>{item.product_name}</td><td>{item.movement_count}</td><td>{Number(item.quantity).toLocaleString('es-CO')} {item.unit}</td><td>{money.format(Number(item.source_cost))}</td></tr>)}</tbody></table></div>
        <div className="notice"><ShieldCheck size={17}/><span>Conciliación: costo reportado {money.format(Number(costTrace?.reconciliation.source_snapshot_direct_cost||0))}; costo trazado {money.format(Number(costTrace?.reconciliation.traced_inventory_issue_cost||0))}; diferencia {money.format(Number(costTrace?.reconciliation.difference||0))}. Movimientos de salida sin vínculo: {costTrace?.reconciliation.unlinked_issue_movements_global??'—'}.</span></div>
        <p className="muted-tag">Cosecha: {Number(costTrace?.harvested_kg||0).toLocaleString('es-CO')} kg · Venta: {Number(costTrace?.sold_kg||0).toLocaleString('es-CO')} kg. El costo por kg se calcula cuando exista cosecha registrada.</p>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Inventario valorizado</h2><p>Existencias calculadas desde movimientos de Biofloc; valoración provisional.</p></div></div>
        <div className="metric-grid">
          <Metric title="Valor comprado" value={money.format(Number(inventory?.totals.purchased_value||0))} icon={<Package/>} note="Entradas" tone="blue"/>
          <Metric title="Costo consumido" value={money.format(Number(inventory?.totals.consumed_value||0))} icon={<Activity/>} note="Salidas" tone="orange"/>
          <Metric title="Valor en existencia" value={money.format(Number(inventory?.totals.on_hand_value||0))} icon={<Package/>} note="Saldo provisional" tone="green"/>
        </div>
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Producto</th><th>Unidad</th><th>Comprado</th><th>Consumido</th><th>Existencia</th><th>Valor existencia</th></tr></thead><tbody>{(inventory?.items||[]).map(item=><tr key={item.product_id}><td>{item.name||("Producto "+item.product_id)}</td><td>{item.unit||"—"}</td><td>{Number(item.purchased_quantity).toLocaleString("es-CO")}</td><td>{Number(item.consumed_quantity).toLocaleString("es-CO")}</td><td>{Number(item.on_hand_quantity).toLocaleString("es-CO")}</td><td>{money.format(Number(item.on_hand_value))}</td></tr>)}</tbody></table></div>
        <p className="muted-tag">Valoración provisional basada en los costos registrados por Biofloc. No es todavía un saldo contable definitivo.</p>
        <div className="panel-heading"><div><h3>Valoración por promedio ponderado móvil</h3><p>Cálculo cronológico informativo; no genera asientos contables.</p></div><span className="muted-tag">{valuation?.status==="VALID"?"Validación superada":"Requiere revisión"}</span></div>
        <div className="metric-grid">
          <Metric title="Compras" value={money.format(Number(valuation?.totals.purchased_value||0))} icon={<Package/>} note="Entradas" tone="blue"/>
          <Metric title="Consumo al promedio" value={money.format(Number(valuation?.totals.consumed_value||0))} icon={<Activity/>} note="Salidas recalculadas" tone="orange"/>
          <Metric title="Existencia al promedio" value={money.format(Number(valuation?.totals.on_hand_value||0))} icon={<Package/>} note="Saldo calculado" tone="green"/>
        </div>
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Producto</th><th>Existencia</th><th>Costo promedio</th><th>Valor calculado</th></tr></thead><tbody>{(valuation?.items||[]).map(item=><tr key={item.product_id}><td>{item.name||("Producto "+item.product_id)}</td><td>{Number(item.quantity).toLocaleString("es-CO")} {item.unit||""}</td><td>{money.format(Number(item.average_unit_cost))}</td><td>{money.format(Number(item.value))}</td></tr>)}</tbody></table></div>
        {(valuation?.issues.length||0)>0&&<div className="login-error account-alert">{valuation?.issues.length} movimientos requieren revisión.</div>}
        <p className="muted-tag">Método promedio ponderado móvil. Los costos de Biofloc se conservan para conciliación.</p>
        <div className="panel-heading"><div><h3>Kárdex de movimientos recientes</h3><p>Últimos 100 movimientos; el saldo acumulado respeta fecha e identificador de origen.</p></div></div>
        <div className="metric-grid">
          <Metric title="Movimientos" value={String(kardex?.checks.movement_count??0)} icon={<Activity/>} note="Total importado" tone="blue"/>
          <Metric title="Entradas de compra" value={String(kardex?.checks.purchase_receipts??0)} icon={<Package/>} note="Referencias DETALLE_COMPRA" tone="green"/>
          <Metric title="Sin vínculo de ciclo" value={String(kardex?.checks.unlinked_non_purchase??0)} icon={<Activity/>} note="Excluye compras de inventario" tone="orange"/>
        </div>
        {(kardex?.checks.unknown_types??0)>0&&<div className="login-error account-alert">Hay movimientos con tipo no clasificado. La valoración requiere revisión.</div>}
        <div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Fecha</th><th>Producto</th><th>Movimiento</th><th>Referencia</th><th>Cantidad</th><th>Costo</th><th>Saldo cantidad</th></tr></thead><tbody>{(kardex?.items||[]).map(item=><tr key={item.source_id}><td>{item.event_date||'—'}</td><td>{item.product_name||('Producto '+item.product_id)}</td><td>{item.movement_type}</td><td>{item.reference_type||'—'} #{item.reference_id||'—'}</td><td>{item.quantity?Number(item.quantity).toLocaleString('es-CO')+' '+(item.unit||''): '—'}</td><td>{item.total_cost?money.format(Number(item.total_cost)):'—'}</td><td>{Number(item.running_quantity).toLocaleString('es-CO')} {item.unit||''}</td></tr>)}</tbody></table></div>
      </section>
      <section className="panel"><div className="panel-heading"><div><h2>Recursos importados</h2><p>Conteo de registros almacenados por tipo de recurso.</p></div></div><div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Recurso</th><th>Registros conservados</th><th>Ausentes en origen</th></tr></thead><tbody>{(data?.source_records||[]).map(r=><tr key={r.source_entity}><td>{r.source_entity}</td><td>{r.total}</td><td>{r.missing_at_source||0}</td></tr>)}</tbody></table></div></section>
    </>}
  </>
}


type Account = { id: string; code: string; name: string; account_type: string; normal_balance: string; parent_id: string | null; liquidity_classification: 'CURRENT'|'NON_CURRENT'|null; cash_flow_activity: 'OPERATING'|'INVESTING'|'FINANCING'; is_inventory: boolean; is_postable: boolean; is_active: boolean }
const accountTypes = [{value:'ASSET',label:'Activo'},{value:'LIABILITY',label:'Pasivo'},{value:'EQUITY',label:'Patrimonio'},{value:'REVENUE',label:'Ingreso'},{value:'EXPENSE',label:'Gasto'},{value:'PRODUCTION_COST',label:'Costo de producción'},{value:'COST_OF_SALES',label:'Costo de ventas'}]

function AccountsPage({token}:{token:string}) {
  const [accounts,setAccounts]=useState<Account[]>([])
  const [loading,setLoading]=useState(true)
  const [saving,setSaving]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [code,setCode]=useState('')
  const [name,setName]=useState('')
  const [type,setType]=useState('ASSET')
  const [balance,setBalance]=useState('D')
  const [parent,setParent]=useState('')
  const [postable,setPostable]=useState(true)
  const [liquidity,setLiquidity]=useState<'CURRENT'|'NON_CURRENT'>('CURRENT')
  const [cashFlowActivity,setCashFlowActivity]=useState<'OPERATING'|'INVESTING'|'FINANCING'>('OPERATING')
  const [inventory,setInventory]=useState(false)
  const [editingId,setEditingId]=useState<string|null>(null)
  const [editingType,setEditingType]=useState('ASSET')
  const [editLiquidity,setEditLiquidity]=useState<'CURRENT'|'NON_CURRENT'>('CURRENT')
  const [editCashFlowActivity,setEditCashFlowActivity]=useState<'OPERATING'|'INVESTING'|'FINANCING'>('OPERATING')
  const [editInventory,setEditInventory]=useState(false)
  async function loadAccounts(){
    setLoading(true);setError('')
    try{const response=await fetch(API_URL+'/accounts',{headers:{Authorization:'Bearer '+token}});const data=await response.json();if(!response.ok)throw new Error(data.detail||'No se pudo consultar el plan de cuentas.');setAccounts(data as Account[])}
    catch(err){setError(err instanceof Error?err.message:'Error de conexión.')}
    finally{setLoading(false)}
  }
  useEffect(()=>{void loadAccounts()},[token])
  async function createAccount(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setError('');setNotice('')
    try{const response=await fetch(API_URL+'/accounts',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({code,name,account_type:type,normal_balance:balance,parent_id:parent||null,is_postable:postable,liquidity_classification:['ASSET','LIABILITY'].includes(type)?liquidity:null,cash_flow_activity:cashFlowActivity,is_inventory:type==='ASSET'?inventory:false})});const data=await response.json();if(!response.ok)throw new Error(data.detail||'No se pudo crear la cuenta.');setNotice('Cuenta '+data.code+' creada correctamente.');setCode('');setName('');setParent('');setInventory(false);setLiquidity('CURRENT');setCashFlowActivity('OPERATING');await loadAccounts()}
    catch(err){setError(err instanceof Error?err.message:'Error al guardar.')}
    finally{setSaving(false)}
  }

  async function saveClassification(accountId:string){
    setSaving(true);setError('');setNotice('')
    try{
      const response=await fetch(API_URL+'/accounts/'+accountId+'/classification',{method:'PATCH',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({cash_flow_activity:editCashFlowActivity,...(['ASSET','LIABILITY'].includes(editingType)?{liquidity_classification:editLiquidity,is_inventory:editInventory}:{})})})
      const data=await response.json();if(!response.ok)throw new Error(data.detail||'No se pudo actualizar la clasificación.')
      setNotice('Clasificación de '+data.code+' actualizada.');setEditingId(null);await loadAccounts()
    }catch(err){setError(err instanceof Error?err.message:'Error al actualizar.')}
    finally{setSaving(false)}
  }
  function startEdit(account:Account){
    setEditingId(account.id);setEditingType(account.account_type);setEditLiquidity(account.liquidity_classification||'CURRENT');setEditCashFlowActivity(account.cash_flow_activity||'OPERATING');setEditInventory(account.is_inventory)
  }
  return <><div className="page-heading"><div><div className="eyebrow">CONTABILIDAD</div><h1>Plan de cuentas</h1><p>Catálogo contable de tu empresa. Las cuentas principales agrupan las cuentas imputables.</p></div><span className="muted-tag">{accounts.length} cuentas</span></div>
    {error&&<div className="login-error account-alert">{error}</div>}{notice&&<div className="notice">{notice}</div>}
    <div className="accounts-layout"><section className="panel"><div className="panel-heading"><div><h2>Catálogo</h2><p>Cuentas contables y su naturaleza</p></div><button className="text-button" onClick={()=>void loadAccounts()}>Actualizar ↻</button></div>
      {loading?<div className="table-empty">Cargando plan de cuentas…</div>:accounts.length===0?<div className="table-empty">No hay cuentas registradas.</div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Código</th><th>Cuenta</th><th>Tipo</th><th>Naturaleza</th><th>Liquidez</th><th>Flujo de efectivo</th><th>Inventario</th><th>Uso</th><th>Acción</th></tr></thead><tbody>{accounts.map(a=><tr key={a.id} className={!a.is_postable?'account-parent':''}><td>{a.code}</td><td>{a.parent_id?'↳ ':''}{a.name}</td><td>{accountTypes.find(t=>t.value===a.account_type)?.label||a.account_type}</td><td>{a.normal_balance==='D'?'Débito':'Crédito'}</td><td>{a.liquidity_classification==='CURRENT'?'Corriente':a.liquidity_classification==='NON_CURRENT'?'No corriente':'—'}</td><td>{a.cash_flow_activity==='OPERATING'?'Operación':a.cash_flow_activity==='INVESTING'?'Inversión':'Financiación'}</td><td>{a.is_inventory?'Sí':'No'}</td><td>{a.is_postable?'Imputable':'Grupo'}</td><td>{a.is_postable?<button type="button" className="text-button" onClick={()=>startEdit(a)}>Editar</button>: '—'}</td></tr>)}</tbody></table></div>}{editingId&&<div className="account-inline-editor"><b>Editar clasificación</b>{['ASSET','LIABILITY'].includes(editingType)&&<label>Liquidez<select value={editLiquidity} onChange={e=>setEditLiquidity(e.target.value as 'CURRENT'|'NON_CURRENT')}><option value="CURRENT">Corriente</option><option value="NON_CURRENT">No corriente</option></select></label>}<label>Actividad de flujo de efectivo<select value={editCashFlowActivity} onChange={e=>setEditCashFlowActivity(e.target.value as "OPERATING"|"INVESTING"|"FINANCING")}><option value="OPERATING">Operación</option><option value="INVESTING">Inversión</option><option value="FINANCING">Financiación</option></select></label>{editingType==='ASSET'&&<label className="check-label"><input type="checkbox" checked={editInventory} onChange={e=>setEditInventory(e.target.checked)}/> Es inventario</label>}<button type="button" className="login-submit" disabled={saving} onClick={()=>void saveClassification(editingId!)}>{saving?'Guardando…':'Guardar cambios'}</button><button type="button" className="text-button" onClick={()=>setEditingId(null)}>Cancelar</button></div>}
    </section>
    <section className="panel account-form-panel"><div className="panel-heading"><div><h2>Nueva cuenta</h2><p>Agrega una cuenta al catálogo</p></div></div><form className="account-form" onSubmit={createAccount}><label>Código<input value={code} onChange={e=>setCode(e.target.value)} placeholder="Ej. 1103" required maxLength={24}/></label><label>Nombre<input value={name} onChange={e=>setName(e.target.value)} placeholder="Nombre de la cuenta" required maxLength={160}/></label><label>Tipo<select value={type} onChange={e=>setType(e.target.value)}>{accountTypes.map(t=><option key={t.value} value={t.value}>{t.label}</option>)}</select></label><label>Naturaleza<select value={balance} onChange={e=>setBalance(e.target.value)}><option value="D">Débito</option><option value="C">Crédito</option></select></label><label>Actividad de flujo de efectivo<select value={cashFlowActivity} onChange={e=>setCashFlowActivity(e.target.value as "OPERATING"|"INVESTING"|"FINANCING")}><option value="OPERATING">Operación</option><option value="INVESTING">Inversión</option><option value="FINANCING">Financiación</option></select></label>{['ASSET','LIABILITY'].includes(type)&&<><label>Clasificación de liquidez<select value={liquidity} onChange={e=>setLiquidity(e.target.value as 'CURRENT'|'NON_CURRENT')}><option value="CURRENT">Corriente</option><option value="NON_CURRENT">No corriente</option></select></label>{type==='ASSET'&&<label className="check-label"><input type="checkbox" checked={inventory} onChange={e=>setInventory(e.target.checked)}/> Es inventario</label>}</>}<label>Cuenta agrupadora<select value={parent} onChange={e=>setParent(e.target.value)}><option value="">Sin cuenta padre</option>{accounts.filter(a=>!a.is_postable).map(a=><option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select></label><label className="check-label"><input type="checkbox" checked={postable} onChange={e=>setPostable(e.target.checked)}/> Permite registrar movimientos</label><button className="login-submit" disabled={saving}>{saving?'Guardando…':'Crear cuenta'}</button></form></section></div>
  </>
}

function Metric({ title, value, icon, note, tone }: { title: string; value: string; icon: ReactNode; note: string; tone: string }) {
  return <div className="metric-card"><div className="metric-top"><span>{title}</span><div className={`metric-icon ${tone}`}>{icon}</div></div><strong>{value}</strong><small>{note}</small></div>
}
