import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
type UserRow = { id:string; email:string; full_name:string; role:string; is_active:boolean; created_at:string }

export default function UsersPage({token}:{token:string}) {
  const [users,setUsers]=useState<UserRow[]>([])
  const [name,setName]=useState('')
  const [email,setEmail]=useState('')
  const [loading,setLoading]=useState(true)
  const [saving,setSaving]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [activationLink,setActivationLink]=useState('')
  async function load(){
    setLoading(true);setError('')
    try{
      const response=await fetch(API_URL+'/users',{headers:{Authorization:'Bearer '+token}})
      const body=await response.json()
      if(!response.ok)throw new Error(body.detail||'No se pudieron consultar los usuarios.')
      setUsers(body.items||[])
    }catch(e){setError(e instanceof Error?e.message:'Error de conexión.')}
    finally{setLoading(false)}
  }
  useEffect(()=>{void load()},[token])
  async function create(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setSaving(true);setError('');setNotice('');setActivationLink('')
    try{
      const response=await fetch(API_URL+'/users',{method:'POST',headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:JSON.stringify({email,full_name:name})})
      const body=await response.json()
      if(!response.ok)throw new Error(body.detail||'No se pudo crear el usuario.')
      setActivationLink(window.location.origin+body.activation_path+'?token='+encodeURIComponent(body.activation_token))
      setNotice('Usuario creado. Copia el enlace ahora y entrégalo por un canal privado. Vence en 30 minutos y solo funciona una vez.')
      setName('');setEmail('');await load()
    }catch(e){setError(e instanceof Error?e.message:'Error al crear el usuario.')}
    finally{setSaving(false)}
  }
  async function deactivate(user:UserRow){
    if(!window.confirm('¿Revocar el acceso de '+user.full_name+'?'))return
    setSaving(true);setError('');setNotice('')
    try{
      const response=await fetch(API_URL+'/users/'+user.id+'/deactivate',{method:'POST',headers:{Authorization:'Bearer '+token}})
      const body=await response.json()
      if(!response.ok)throw new Error(body.detail||'No se pudo revocar el acceso.')
      setNotice('Acceso revocado.');await load()
    }catch(e){setError(e instanceof Error?e.message:'Error al revocar acceso.')}
    finally{setSaving(false)}
  }
  return <div>
    <div className="page-heading"><div><div className="eyebrow">ADMINISTRACIÓN · SEGURIDAD</div><h1>Usuarios</h1><p>Crea y revoca accesos temporales con permisos limitados.</p></div><button className="text-button" onClick={()=>void load()} disabled={loading||saving}>Actualizar ↻</button></div>
    {error&&<div className="login-error account-alert">{error}</div>}
    {notice&&<div className="notice">{notice}</div>}
    {activationLink&&<section className="panel user-invite-panel"><div className="panel-heading"><div><h2>Enlace de activación · mostrar una sola vez</h2><p>El destinatario establecerá su propia contraseña. El enlace vence en 30 minutos.</p></div></div><textarea readOnly value={activationLink} rows={3}/><button className="login-submit" onClick={()=>void navigator.clipboard.writeText(activationLink)}>Copiar enlace de activación</button></section>}
    <div className="accounts-layout">
      <section className="panel"><div className="panel-heading"><div><h2>Usuarios de la empresa</h2><p>El operador de integración solo puede ejecutar tareas de Biofloc.</p></div></div>
        {loading?<div className="table-empty">Consultando usuarios…</div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Usuario</th><th>Rol</th><th>Estado</th><th>Acción</th></tr></thead><tbody>{users.map(user=><tr key={user.id}><td><b>{user.full_name}</b><br/>{user.email}</td><td>{user.role}</td><td>{user.is_active?'Activo':'Inactivo'}</td><td>{user.role!=='OWNER'&&user.is_active?<button className="text-button" disabled={saving} onClick={()=>void deactivate(user)}>Revocar acceso</button>:'—'}</td></tr>)}</tbody></table></div>}
      </section>
      <section className="panel account-form-panel"><div className="panel-heading"><div><h2>Crear operador temporal</h2><p>Sin permisos de administración ni contabilidad.</p></div></div>
        <form className="account-form" onSubmit={create}>
          <label>Nombre completo<input value={name} onChange={e=>setName(e.target.value)} minLength={2} maxLength={160} required placeholder="Nombre del usuario"/></label>
          <label>Correo electrónico<input type="email" value={email} onChange={e=>setEmail(e.target.value)} maxLength={254} required placeholder="usuario@correo.com"/></label>
          <label>Rol<input value="Operador de integración Biofloc" readOnly/></label>
          <button className="login-submit" disabled={saving}>{saving?'Procesando…':'Crear usuario y generar enlace'}</button>
        </form>
      </section>
    </div>
  </div>
}
