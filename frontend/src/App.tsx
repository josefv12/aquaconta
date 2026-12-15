import { useState } from 'react'
import {
  Activity, ArrowDownLeft, ArrowLeftRight, ArrowUpRight, Banknote,
  BookOpen, ChartNoAxesCombined, ChevronDown, CircleHelp, Fish,
  LayoutDashboard, Menu, Package, Settings, ShieldCheck, Wallet,
} from 'lucide-react'

type NavItem = { label: string; icon: typeof LayoutDashboard }
const sections: { title: string; items: NavItem[] }[] = [
  { title: 'GENERAL', items: [{ label: 'Panel principal', icon: LayoutDashboard }, { label: 'Ciclos productivos', icon: Fish }] },
  { title: 'FINANZAS', items: [{ label: 'Caja y bancos', icon: Wallet }, { label: 'Movimientos', icon: ArrowLeftRight }, { label: 'Cuentas por cobrar', icon: ArrowDownLeft }, { label: 'Cuentas por pagar', icon: ArrowUpRight }, { label: 'Costos de producción', icon: Package }] },
  { title: 'CONTABILIDAD', items: [{ label: 'Comprobantes', icon: BookOpen }, { label: 'Informes financieros', icon: ChartNoAxesCombined }] },
]
const money = new Intl.NumberFormat('es-CO', { style: 'currency', currency: 'COP', maximumFractionDigits: 0 })

export default function App() {
  const [active, setActive] = useState('Panel principal')
  const [menuOpen, setMenuOpen] = useState(false)
  const [period, setPeriod] = useState('Este mes')
  return <div className="shell">
    <aside className={`sidebar ${menuOpen ? 'open' : ''}`}>
      <div className="brand"><div className="brand-mark"><Fish size={23}/></div><div><strong>AquaConta</strong><small>GESTIÓN FINANCIERA</small></div></div>
      <div className="business-switch"><div className="business-avatar">AC</div><div><b>Mi empresa</b><small>Cuenta principal</small></div><ChevronDown size={16}/></div>
      <nav>{sections.map(section => <div className="nav-section" key={section.title}><span className="nav-heading">{section.title}</span>{section.items.map(item => <button key={item.label} className={`nav-link ${active === item.label ? 'selected' : ''}`} onClick={() => { setActive(item.label); setMenuOpen(false) }}><item.icon size={18}/><span>{item.label}</span></button>)}</div>)}</nav>
      <div className="sidebar-bottom"><button className="nav-link"><Settings size={18}/>Configuración</button><button className="nav-link"><CircleHelp size={18}/>Ayuda</button><div className="profile"><div className="profile-avatar">AC</div><div><b>Administrador</b><small>Propietario</small></div><ChevronDown size={16}/></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><button className="mobile-menu" onClick={() => setMenuOpen(!menuOpen)}><Menu/></button><div className="breadcrumbs">AquaConta <span>/</span> <b>{active}</b></div><div className="top-actions"><span className="secure"><ShieldCheck size={15}/> Entorno privado</span><div className="top-avatar">AC</div></div></header>
      <div className="content">
        <div className="page-heading"><div><div className="eyebrow">RESUMEN FINANCIERO</div><h1>{active}</h1><p>Controla la salud financiera de tu operación piscícola.</p></div><select value={period} onChange={e => setPeriod(e.target.value)}><option>Este mes</option><option>Últimos 3 meses</option><option>Este año</option></select></div>
        <div className="notice"><Activity size={17}/><span><b>Base inicial:</b> la interfaz está lista para conectar datos reales. Los indicadores no se inventan ni se muestran como resultados reales mientras no existan registros.</span></div>
        <section className="metric-grid">
          <Metric title="Saldo disponible" value={money.format(0)} icon={<Wallet/>} note="Caja y cuentas bancarias" tone="green"/>
          <Metric title="Ingresos del periodo" value={money.format(0)} icon={<ArrowDownLeft/>} note="Ventas y otros ingresos" tone="blue"/>
          <Metric title="Egresos del periodo" value={money.format(0)} icon={<ArrowUpRight/>} note="Gastos y costos registrados" tone="orange"/>
          <Metric title="Por cobrar" value={money.format(0)} icon={<Banknote/>} note="Cartera pendiente" tone="purple"/>
        </section>
        <div className="dashboard-grid">
          <section className="panel chart-panel"><div className="panel-heading"><div><h2>Flujo de dinero</h2><p>Ingresos y egresos por periodo</p></div><span className="muted-tag">{period}</span></div><div className="empty-chart"><div className="chart-lines"><i/><i/><i/><i/></div><div className="chart-empty-content"><div className="chart-icon"><ChartNoAxesCombined size={23}/></div><b>Tu flujo financiero aparecerá aquí</b><span>Cuando registres ingresos y egresos, verás su evolución.</span></div></div><div className="legend"><span><i className="dot income"/>Ingresos</span><span><i className="dot expense"/>Egresos</span></div></section>
          <section className="panel"><div className="panel-heading"><div><h2>Ciclos productivos</h2><p>Resumen financiero por lote</p></div><button className="text-button" onClick={() => setActive('Ciclos productivos')}>Ver ciclos →</button></div><div className="empty-state"><div className="empty-icon"><Fish size={24}/></div><b>Aún no hay ciclos sincronizados</b><span>Conecta Biofloc para consultar ciclos y costos.</span></div></section>
        </div>
        <section className="panel activity-panel"><div className="panel-heading"><div><h2>Movimientos recientes</h2><p>Últimos registros financieros</p></div><button className="text-button" onClick={() => setActive('Movimientos')}>Ver movimientos →</button></div><div className="table-empty"><div className="empty-icon small"><ArrowLeftRight size={19}/></div><span>No hay movimientos registrados todavía.</span></div></section>
        <footer>AquaConta <span>•</span> Gestión financiera y contable <span>•</span> COP</footer>
      </div>
    </main>
  </div>
}

function Metric({ title, value, icon, note, tone }: { title: string; value: string; icon: React.ReactNode; note: string; tone: string }) {
  return <div className="metric-card"><div className="metric-top"><span>{title}</span><div className={`metric-icon ${tone}`}>{icon}</div></div><strong>{value}</strong><small>{note}</small></div>
}
