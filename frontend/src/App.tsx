import { FormEvent, useState } from 'react'
import { Activity, ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Banknote, BookOpen, ChartNoAxesCombined, ChevronDown, CircleHelp, Fish, LayoutDashboard, LogOut, Menu, Package, Settings, ShieldCheck, Wallet } from 'lucide-react'

type NavItem = { label: string; icon: typeof LayoutDashboard }
type Session = { access_token: string; user: { full_name: string; email: string }; business: { name: string; role: string } }
const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
const sections: { title: string; items: NavItem[] }[] = [
  { title: 'GENERAL', items: [{ label: 'Panel principal', icon: LayoutDashboard }, { label: 'Ciclos productivos', icon: Fish }] },
  { title: 'FINANZAS', items: [{ label: 'Caja y bancos', icon: Wallet }, { label: 'Movimientos', icon: ArrowLeftRight }, { label: 'Cuentas por cobrar', icon: ArrowDownLeft }, { label: 'Cuentas por pagar', icon: ArrowUpRight }, { label: 'Costos de producción', icon: Package }] },
  { title: 'CONTABILIDAD', items: [{ label: 'Comprobantes', icon: BookOpen }, { label: 'Informes financieros', icon: ChartNoAxesCombined }] },
]
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  if (!session) return <LoginScreen onLogin={setSession} />
  return <Dashboard session={session} onLogout={() => setSession(null)} />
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
  const [active, setActive] = useState('Panel principal')
  const [menuOpen, setMenuOpen] = useState(false)
  const [period, setPeriod] = useState('Este mes')
  return <div className="shell">
    <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
      <div className="brand"><div className="brand-mark"><Fish size={23}/></div><div><strong>AquaConta</strong><small>GESTIÓN FINANCIERA</small></div></div>
      <div className="business-switch"><div className="business-avatar">AC</div><div><b>{session.business.name}</b><small>Cuenta principal</small></div><ChevronDown size={16}/></div>
      <nav>{sections.map(section => <div className="nav-section" key={section.title}><span className="nav-heading">{section.title}</span>{section.items.map(item => <button key={item.label} className={`nav-link ${active === item.label ? 'selected' : ''}`} onClick={() => { setActive(item.label); setMenuOpen(false) }}><item.icon size={18}/><span>{item.label}</span></button>)}</div>)}</nav>
      <div className="sidebar-bottom"><button className="nav-link"><Settings size={18}/>Configuración</button><button className="nav-link"><CircleHelp size={18}/>Ayuda</button><div className="profile"><div className="profile-avatar">{session.user.full_name.slice(0,1).toUpperCase()}</div><div><b>{session.user.full_name}</b><small>{session.business.role}</small></div><button className="logout-icon" title="Cerrar sesión" onClick={onLogout}><LogOut size={16}/></button></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><button className="mobile-menu" onClick={() => setMenuOpen(!menuOpen)}><Menu/></button><div className="breadcrumbs">AquaConta <span>/</span> <b>{active}</b></div><div className="top-actions"><span className="secure"><ShieldCheck size={15}/> Sesión protegida</span><button className="logout-button" onClick={onLogout}>Cerrar sesión</button><div className="top-avatar">{session.user.full_name.slice(0,1).toUpperCase()}</div></div></header>
      <div className="content">
        <div className="page-heading"><div><div className="eyebrow">RESUMEN FINANCIERO</div><h1>{active}</h1><p>Controla la salud financiera de tu operación piscícola.</p></div><select value={period} onChange={e => setPeriod(e.target.value)}><option>Este mes</option><option>Últimos 3 meses</option><option>Este año</option></select></div>
        <div className="notice"><Activity size={17}/><span><b>Configuración inicial:</b> los indicadores se conectarán a los movimientos reales a medida que activemos los módulos financieros.</span></div>
        <section className="metric-grid"><Metric title="Saldo disponible" value={money.format(0)} icon={<Wallet/>} note="Caja y cuentas bancarias" tone="green"/><Metric title="Ingresos del periodo" value={money.format(0)} icon={<ArrowDownLeft/>} note="Ventas y otros ingresos" tone="blue"/><Metric title="Egresos del periodo" value={money.format(0)} icon={<ArrowUpRight/>} note="Gastos y costos registrados" tone="orange"/><Metric title="Por cobrar" value={money.format(0)} icon={<Banknote/>} note="Cartera pendiente" tone="purple"/></section>
        <div className="dashboard-grid"><section className="panel chart-panel"><div className="panel-heading"><div><h2>Flujo de dinero</h2><p>Ingresos y egresos por periodo</p></div><span className="muted-tag">{period}</span></div><div className="empty-chart"><div className="chart-lines"><i/><i/><i/><i/></div><div className="chart-empty-content"><div className="chart-icon"><ChartNoAxesCombined size={23}/></div><b>Tu flujo financiero aparecerá aquí</b><span>Cuando registres movimientos, verás su evolución.</span></div></div><div className="legend"><span><i className="dot income"/>Ingresos</span><span><i className="dot expense"/>Egresos</span></div></section><section className="panel"><div className="panel-heading"><div><h2>Ciclos productivos</h2><p>Resumen financiero por lote</p></div><button className="text-button" onClick={() => setActive('Ciclos productivos')}>Ver ciclos →</button></div><div className="empty-state"><div className="empty-icon"><Fish size={24}/></div><b>Aún no hay ciclos sincronizados</b><span>Conecta Biofloc para consultar ciclos y costos.</span></div></section></div>
        <section className="panel activity-panel"><div className="panel-heading"><div><h2>Movimientos recientes</h2><p>Últimos registros financieros</p></div><button className="text-button" onClick={() => setActive('Movimientos')}>Ver movimientos →</button></div><div className="table-empty"><div className="empty-icon small"><ArrowLeftRight size={19}/></div><span>No hay movimientos registrados todavía.</span></div></section>
        <footer>AquaConta <span>•</span> Gestión financiera y contable <span>•</span> COP</footer>
      </div>
    </main>
  </div>
}

function Metric({ title, value, icon, note, tone }: { title: string; value: string; icon: React.ReactNode; note: string; tone: string }) {
  return <div className="metric-card"><div className="metric-top"><span>{title}</span><div className={`metric-icon ${tone}`}>{icon}</div></div><strong>{value}</strong><small>{note}</small></div>
}
