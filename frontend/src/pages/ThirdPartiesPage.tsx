import { useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { RefreshCw, Search, UserRoundPlus, Users } from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
type PartyType = 'CUSTOMER' | 'SUPPLIER' | 'EMPLOYEE' | 'OTHER'
type Party = { id:string; party_type:PartyType; display_name:string; document_type:string|null; document_number:string|null; email:string|null; phone:string|null; address:string|null; is_active:boolean; created_at:string }
const types: {value:PartyType;label:string}[] = [{value:'CUSTOMER',label:'Cliente'},{value:'SUPPLIER',label:'Proveedor'},{value:'EMPLOYEE',label:'Empleado'},{value:'OTHER',label:'Otro'}]
const docTypes = ['CC','NIT','CE','PP','TI','OTRO']

export default function ThirdPartiesPage({token}:{token:string}) {
  const [parties,setParties]=useState<Party[]>([])
  const [loading,setLoading]=useState(true)
  const [saving,setSaving]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [search,setSearch]=useState('')
  const [filter,setFilter]=useState('ALL')
  const [statusFilter,setStatusFilter]=useState('ALL')
  const [editingId,setEditingId]=useState<string|null>(null)
  const [partyType,setPartyType]=useState<PartyType>('CUSTOMER')
  const [name,setName]=useState('')
  const [documentType,setDocumentType]=useState('CC')
  const [documentNumber,setDocumentNumber]=useState('')
  const [email,setEmail]=useState('')
  const [phone,setPhone]=useState('')
  const [address,setAddress]=useState('')

  async function request(path:string,options:RequestInit={}) {
    const headers=new Headers(options.headers)
    headers.set('Authorization','Bearer '+token)
    const response=await fetch(API_URL+path,{...options,headers})
    const data=await response.json()
    if(!response.ok) throw new Error(data.detail||'No se pudo completar la operación.')
    return data
  }
  async function load() {
    setLoading(true);setError('')
    try { const data=await request('/third-parties?include_inactive=true');setParties(data as Party[]) }
    catch(err) { setError(err instanceof Error?err.message:'Error de conexión.') }
    finally { setLoading(false) }
  }
  useEffect(()=>{void load()},[token])

  const visible=useMemo(()=>parties.filter(p=>{
    const matchesType=filter==='ALL'||p.party_type===filter
    const matchesStatus=statusFilter==='ALL'||(statusFilter==='ACTIVE'&&p.is_active)||(statusFilter==='INACTIVE'&&!p.is_active)
    const q=search.trim().toLocaleLowerCase()
    const matchesSearch=!q||[p.display_name,p.document_number||'',p.email||'',p.phone||''].some(v=>v.toLocaleLowerCase().includes(q))
    return matchesType&&matchesStatus&&matchesSearch
  }),[parties,filter,statusFilter,search])

  async function create(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();setSaving(true);setError('');setNotice('')
    try {
      const payload={party_type:partyType,display_name:name.trim(),document_type:documentType||null,
        document_number:documentNumber.trim()||null,email:email.trim()||null,
        phone:phone.trim()||null,address:address.trim()||null}
      if(editingId){
        await request('/third-parties/'+editingId,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
        setNotice('Datos del tercero actualizados correctamente.')
      }else{
        await request('/third-parties',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
        setNotice('Tercero creado correctamente. Ya puedes asociarlo a un comprobante o movimiento.')
      }
      setEditingId(null);setName('');setDocumentNumber('');setEmail('');setPhone('');setAddress('')
      await load()
    } catch(err) { setError(err instanceof Error?err.message:'No se pudo crear el tercero.') }
    finally { setSaving(false) }
  }
  function beginEdit(p:Party){
    setEditingId(p.id);setPartyType(p.party_type);setName(p.display_name)
    setDocumentType(p.document_type||'CC');setDocumentNumber(p.document_number||'')
    setEmail(p.email||'');setPhone(p.phone||'');setAddress(p.address||'')
    setError('');setNotice('')
  }
  function cancelEdit(){
    setEditingId(null);setPartyType('CUSTOMER');setName('');setDocumentType('CC')
    setDocumentNumber('');setEmail('');setPhone('');setAddress('')
  }
  async function reactivate(id:string){
    setSaving(true);setError('');setNotice('')
    try{await request('/third-parties/'+id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({is_active:true})});setNotice('Tercero reactivado.');await load()}
    catch(err){setError(err instanceof Error?err.message:'No se pudo reactivar.')}
    finally{setSaving(false)}
  }

  async function deactivate(id:string) {
    if(!window.confirm('¿Desactivar este tercero? No se eliminará su historial contable.')) return
    setSaving(true);setError('');setNotice('')
    try { await request('/third-parties/'+id+'/deactivate',{method:'PATCH'});setNotice('Tercero desactivado. Su historial contable se conserva.');await load() }
    catch(err) { setError(err instanceof Error?err.message:'No se pudo desactivar.') }
    finally { setSaving(false) }
  }

  return <>
    <div className="page-heading"><div><div className="eyebrow">FINANZAS</div><h1>Clientes y proveedores</h1><p>Directorio de terceros asociados a comprobantes y movimientos de AquaConta.</p></div><button className="cash-refresh" onClick={()=>void load()} disabled={loading}><RefreshCw size={14}/> Actualizar</button></div>
    {error&&<div className="login-error account-alert">{error}</div>}{notice&&<div className="notice">{notice}</div>}
    <div className="third-party-layout">
      <section className="panel third-party-form-panel">
        <div className="panel-heading"><div><h2>{editingId?'Editar tercero':'Registrar tercero'}</h2><p>Guarda los datos de identificación y contacto.</p></div><UserRoundPlus size={19}/></div>
        <form className="account-form" onSubmit={create}>
          <label>Tipo de tercero<select value={partyType} onChange={e=>setPartyType(e.target.value as PartyType)}>{types.map(t=><option key={t.value} value={t.value}>{t.label}</option>)}</select></label>
          <label>Nombre o razón social<input value={name} onChange={e=>setName(e.target.value)} minLength={2} maxLength={180} required placeholder="Nombre completo o empresa"/></label>
          <div className="third-party-fields"><label>Tipo de documento<select value={documentType} onChange={e=>setDocumentType(e.target.value)}>{docTypes.map(d=><option key={d} value={d}>{d}</option>)}</select></label><label>Número de documento<input value={documentNumber} onChange={e=>setDocumentNumber(e.target.value)} maxLength={40} placeholder="Número"/></label></div>
          <label>Correo electrónico<input type="email" value={email} onChange={e=>setEmail(e.target.value)} maxLength={254} placeholder="correo@ejemplo.com"/></label>
          <label>Teléfono<input value={phone} onChange={e=>setPhone(e.target.value)} maxLength={40} placeholder="Teléfono de contacto"/></label>
          <label>Dirección<input value={address} onChange={e=>setAddress(e.target.value)} maxLength={1000} placeholder="Dirección (opcional)"/></label>
          <button className="login-submit" disabled={saving}>{saving?'Guardando…':editingId?'Guardar cambios':'Guardar tercero'}</button>{editingId&&<button type="button" className="text-button" onClick={cancelEdit}>Cancelar edición</button>}
        </form>
      </section>
      <section className="panel third-party-list-panel">
        <div className="panel-heading"><div><h2>Directorio</h2><p>{parties.length} registros · {parties.filter(p=>p.is_active).length} activos</p></div><Users size={19}/></div>
        <div className="third-party-filters"><label className="third-party-search"><Search size={15}/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Buscar por nombre, documento o contacto"/></label><select value={filter} onChange={e=>setFilter(e.target.value)}><option value="ALL">Todos los tipos</option>{types.map(t=><option key={t.value} value={t.value}>{t.label}</option>)}</select><select value={statusFilter} onChange={e=>setStatusFilter(e.target.value)}><option value="ALL">Todos los estados</option><option value="ACTIVE">Activos</option><option value="INACTIVE">Inactivos</option></select></div>
        {loading?<div className="table-empty">Cargando terceros…</div>:visible.length===0?<div className="table-empty">No hay terceros que coincidan con la búsqueda.</div>:
          <div className="accounts-table-wrap"><table className="accounts-table third-party-table"><thead><tr><th>Tercero</th><th>Tipo</th><th>Documento</th><th>Contacto</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{visible.map(p=><tr key={p.id}><td><b>{p.display_name}</b></td><td>{types.find(t=>t.value===p.party_type)?.label||p.party_type}</td><td>{p.document_type||'—'} {p.document_number||''}</td><td>{p.phone||p.email||'—'}</td><td><span className={p.is_active?'party-active':'party-inactive'}>{p.is_active?'Activo':'Inactivo'}</span></td><td><button className="text-button" disabled={saving} onClick={()=>beginEdit(p)}>Editar</button>{p.is_active?<button className="text-button" disabled={saving} onClick={()=>void deactivate(p.id)}>Desactivar</button>:<button className="text-button" disabled={saving} onClick={()=>void reactivate(p.id)}>Reactivar</button>}</td></tr>)}</tbody></table></div>}
        <p className="cash-note">Los terceros inactivos no se podrán seleccionar en nuevos comprobantes. Los comprobantes anteriores conservan su asociación e historial.</p>
      </section>
    </div>
  </>
}
