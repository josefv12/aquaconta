import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Plus, Trash2, RefreshCw, FileText, Paperclip, Download } from 'lucide-react'

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1'
type Account = { id: string; code: string; name: string; is_postable: boolean; is_active: boolean }
type Period = { id: string; year: number; month: number; status: string }
type ThirdParty = { id: string; display_name: string; party_type: string; is_active: boolean }
type Line = { account_id: string; debit: string; credit: string; memo: string }
type Voucher = { id: string; voucher_number: number; voucher_type: string; description: string; status: string; entry_date: string; reversal_of_voucher_id?: string | null; debit_total: string; credit_total: string; lines: Line[] }
type VoucherDocument = { id: string; voucher_id: string; file_name: string; content_type: string; size_bytes: number; uploaded_at: string | null }
const monthNames = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre']
const currency = new Intl.NumberFormat('es-CO',{style:'currency',currency:'COP',maximumFractionDigits:2})
const blankLine = (): Line => ({account_id:'',debit:'',credit:'',memo:''})

export default function VouchersPage({token}:{token:string}) {
  const [accounts,setAccounts]=useState<Account[]>([])
  const [periods,setPeriods]=useState<Period[]>([])
  const [vouchers,setVouchers]=useState<Voucher[]>([])
  const [thirdParties,setThirdParties]=useState<ThirdParty[]>([])
  const [voucherType,setVoucherType]=useState<'GENERAL'|'RECEIPT'|'PAYMENT'>('GENERAL')
  const [thirdPartyId,setThirdPartyId]=useState('')
  const [periodId,setPeriodId]=useState('')
  const [entryDate,setEntryDate]=useState(new Date().toLocaleDateString('en-CA'))
  const [description,setDescription]=useState('')
  const [lines,setLines]=useState<Line[]>([blankLine(),blankLine()])
  const [loading,setLoading]=useState(true)
  const [saving,setSaving]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [documents,setDocuments]=useState<Record<string,VoucherDocument[]>>({})
  const [uploadingId,setUploadingId]=useState('')
  const openPeriods=periods.filter(p=>p.status==='OPEN'||p.status==='REOPENED')
  const debitTotal=lines.reduce((sum,line)=>sum+(Number(line.debit)||0),0)
  const creditTotal=lines.reduce((sum,line)=>sum+(Number(line.credit)||0),0)
  async function request(path:string,options:RequestInit={}) {
    const headers=new Headers(options.headers);headers.set('Authorization','Bearer '+token);const response=await fetch(API_URL+path,{...options,headers})
    const data=await response.json()
    if(!response.ok)throw new Error(data.detail||'No se pudo completar la operación.')
    return data
  }
  async function load() {
    setLoading(true);setError('')
    try {
      const [a,p,v,t]=await Promise.all([request('/accounts'),request('/periods'),request('/vouchers'),request('/third-parties')])
      setAccounts(a as Account[]);setPeriods(p as Period[]);setVouchers(v as Voucher[]);setThirdParties(t as ThirdParty[])
      const active=(p as Period[]).find(x=>x.status==='OPEN'||x.status==='REOPENED')
      if(active&&!periodId)setPeriodId(active.id)
    } catch(err) {setError(err instanceof Error?err.message:'Error de conexión.')}
    finally {setLoading(false)}
  }
  useEffect(()=>{void load()},[token])
  function updateLine(index:number,key:keyof Line,value:string) {
    setLines(current=>current.map((line,i)=>i===index?{...line,[key]:value,...(key==='debit'&&value?{credit:''}:{}),...(key==='credit'&&value?{debit:''}:{})}:line))
  }
  async function createVoucher(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();setSaving(true);setError('');setNotice('')
    try {
      const payload={voucher_type:voucherType,third_party_id:thirdPartyId||null,accounting_period_id:periodId,entry_date:entryDate,description,lines:lines.map(line=>({account_id:line.account_id,debit:line.debit||'0.00',credit:line.credit||'0.00',memo:line.memo||null}))}
      await request('/vouchers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
      setNotice('Comprobante creado en borrador. Puedes revisarlo y contabilizarlo.')
      setDescription('');setLines([blankLine(),blankLine()]);setThirdPartyId('');setVoucherType('GENERAL');await load()
    } catch(err) {setError(err instanceof Error?err.message:'Error al crear comprobante.')}
    finally {setSaving(false)}
  }
  async function loadDocuments(voucherId:string) {
    try { const data=await request('/vouchers/'+voucherId+'/documents'); setDocuments(current=>({...current,[voucherId]:data as VoucherDocument[]})) }
    catch(err) { setError(err instanceof Error?err.message:'No fue posible consultar los soportes.') }
  }
  async function uploadDocument(voucherId:string,file?:File) {
    if(!file)return
    setUploadingId(voucherId);setError('');setNotice('')
    try {
      const formData=new FormData()
      formData.append('file',file)
      const uploaded=await request('/vouchers/'+voucherId+'/documents/upload',{method:'POST',body:formData})
      if(!uploaded)throw new Error('No fue posible registrar el soporte en Neon Storage.')
      setNotice('Soporte adjuntado al comprobante #'+vouchers.find(v=>v.id===voucherId)?.voucher_number+'.')
      await loadDocuments(voucherId)
    } catch(err) { setError(err instanceof Error?err.message:'No fue posible adjuntar el soporte.') }
    finally { setUploadingId('') }
  }
  async function downloadDocument(voucherId:string,documentId:string) {
    try {
      const response=await fetch(API_URL+'/vouchers/'+voucherId+'/documents/'+documentId+'/download',{headers:{Authorization:'Bearer '+token}})
      if(!response.ok) {
        let message='No fue posible descargar el soporte.'
        try { const data=await response.json(); message=data.detail||message } catch {}
        throw new Error(message)
      }
      const blob=await response.blob()
      const objectUrl=URL.createObjectURL(blob)
      const disposition=response.headers.get('Content-Disposition')||''
      const encodedName=disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
      const plainName=disposition.match(/filename="([^"]+)"/i)?.[1]
      const fileName=encodedName?decodeURIComponent(encodedName):plainName||'comprobante'
      const link=document.createElement('a')
      link.href=objectUrl
      link.download=fileName
      document.body.appendChild(link)
      link.click()
      link.remove()
      window.setTimeout(()=>URL.revokeObjectURL(objectUrl), 60_000)
    } catch(err) { setError(err instanceof Error?err.message:'No fue posible descargar el soporte.') }
  }
  async function reverseVoucher(id:string) {
    const reason=window.prompt('Indica el motivo de la reversión (mínimo 3 caracteres):')
    if(reason===null||reason.trim().length<3)return
    if(!window.confirm('¿Confirmas la reversión? Se creará un nuevo comprobante contabilizado con los movimientos invertidos.'))return
    setError('');setNotice('')
    try {
      const entryDate=new Date().toLocaleDateString('en-CA')
      const result=await request('/vouchers/'+id+'/reverse',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({entry_date:entryDate,reason:reason.trim()})})
      setNotice('Comprobante revertido. Nuevo comprobante #'+result.reversal_voucher_number+'.')
      await load()
    } catch(err) {setError(err instanceof Error?err.message:'No fue posible revertir el comprobante.')}
  }
  async function postVoucher(id:string) {
    setError('');setNotice('')
    try {await request('/vouchers/'+id+'/post',{method:'POST'});setNotice('Comprobante contabilizado correctamente.');await load()}
    catch(err) {setError(err instanceof Error?err.message:'No fue posible contabilizar.')}
  }
  return <>
    <div className="page-heading"><div><div className="eyebrow">CONTABILIDAD</div><h1>Comprobantes</h1><p>Registra movimientos contables y contabiliza solo cuando estén balanceados.</p></div><span className="muted-tag">{vouchers.length} comprobantes</span></div>
    {error&&<div className="login-error account-alert">{error}</div>}{notice&&<div className="notice">{notice}</div>}
    <section className="panel voucher-form-panel"><div className="panel-heading"><div><h2>Nuevo comprobante</h2><p>Débitos y créditos deben coincidir.</p></div><span className="muted-tag">Borrador</span></div>
      <form className="voucher-form" onSubmit={createVoucher}>
        <div className="voucher-meta"><label>Tipo de comprobante<select value={voucherType} onChange={e=>setVoucherType(e.target.value as 'GENERAL'|'RECEIPT'|'PAYMENT')}><option value="GENERAL">General · factura / causación</option><option value="RECEIPT">Recibo de caja · ingreso</option><option value="PAYMENT">Comprobante de egreso · pago</option></select></label><label>Tercero<select value={thirdPartyId} onChange={e=>setThirdPartyId(e.target.value)}><option value="">Sin tercero</option>{thirdParties.filter(p=>p.is_active).map(p=><option key={p.id} value={p.id}>{p.display_name} · {p.party_type==='CUSTOMER'?'Cliente':p.party_type==='SUPPLIER'?'Proveedor':p.party_type}</option>)}</select></label></div><div className="voucher-meta"><label>Periodo contable<select value={periodId} onChange={e=>setPeriodId(e.target.value)} required><option value="">Selecciona un periodo</option>{openPeriods.map(p=><option key={p.id} value={p.id}>{monthNames[p.month-1]} {p.year}</option>)}</select></label><label>Fecha<input type="date" value={entryDate} onChange={e=>setEntryDate(e.target.value)} required/></label></div>
        <label>Descripción<input value={description} onChange={e=>setDescription(e.target.value)} placeholder="Ej. Compra de alimento pagada" minLength={3} maxLength={1000} required/></label>
        <div className="voucher-lines-head"><b>Detalle contable</b><span>{lines.length} líneas</span></div>
        <div className="voucher-line-labels"><span>Cuenta</span><span>Débito (COP)</span><span>Crédito (COP)</span><span></span></div>
        {lines.map((line,index)=><div className="voucher-line" key={index}><select value={line.account_id} onChange={e=>updateLine(index,'account_id',e.target.value)} required><option value="">Selecciona cuenta</option>{accounts.filter(a=>a.is_postable&&a.is_active).map(a=><option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}</select><input type="number" min="0" step="0.01" value={line.debit} onChange={e=>updateLine(index,'debit',e.target.value)} placeholder="0.00"/><input type="number" min="0" step="0.01" value={line.credit} onChange={e=>updateLine(index,'credit',e.target.value)} placeholder="0.00"/><button type="button" className="remove-line" title="Eliminar línea" disabled={lines.length<=2} onClick={()=>setLines(current=>current.filter((_,i)=>i!==index))}><Trash2 size={15}/></button></div>)}
        <button type="button" className="add-line" onClick={()=>setLines(current=>[...current,blankLine()])}><Plus size={15}/> Agregar línea</button>
        <div className="voucher-totals"><div><span>Total débitos</span><b>{currency.format(debitTotal)}</b></div><div><span>Total créditos</span><b>{currency.format(creditTotal)}</b></div><div className={Math.round((debitTotal-creditTotal)*100)===0&&debitTotal>0?'balanced':'unbalanced'}><span>Diferencia</span><b>{currency.format(debitTotal-creditTotal)}</b></div></div>
        <button className="login-submit voucher-submit" disabled={saving||!periodId||Math.round((debitTotal-creditTotal)*100)!==0||debitTotal<=0}>{saving?'Guardando…':'Guardar comprobante en borrador'}</button>
      </form>
    </section>
    <section className="panel voucher-list-panel"><div className="panel-heading"><div><h2>Historial de comprobantes</h2><p>Los comprobantes contabilizados quedan protegidos contra edición.</p></div><button className="text-button" onClick={()=>void load()}><RefreshCw size={13}/> Actualizar</button></div>
      {loading?<div className="table-empty">Cargando comprobantes…</div>:vouchers.length===0?<div className="table-empty"><div className="empty-icon small"><FileText size={18}/></div>No hay comprobantes todavía.</div>:<div className="accounts-table-wrap"><table className="accounts-table"><thead><tr><th>Número</th><th>Fecha</th><th>Tipo</th><th>Descripción</th><th>Débito</th><th>Crédito</th><th>Estado</th><th></th></tr></thead><tbody>{vouchers.map(v=><tr key={v.id}><td>#{v.voucher_number}</td><td>{v.entry_date}</td><td>{v.voucher_type==='RECEIPT'?'Recibo':v.voucher_type==='PAYMENT'?'Egreso':v.voucher_type==='GENERAL'?'General':v.voucher_type==='REVERSAL'?'Reversión':v.voucher_type}</td><td>{v.reversal_of_voucher_id?'Reversión · ':''}{v.description}</td><td>{currency.format(Number(v.debit_total))}</td><td>{currency.format(Number(v.credit_total))}</td><td><span className={'voucher-status '+(v.status==='POSTED'?'posted':v.status==='REVERSED'?'reversed':'draft')}>{v.status==='POSTED'?'Contabilizado':v.status==='REVERSED'?'Revertido':'Borrador'}</span></td><td><div className="voucher-actions">{v.status==='DRAFT'&&<button className="text-button" onClick={()=>void postVoucher(v.id)}>Contabilizar</button>}{v.status==='POSTED'&&v.voucher_type!=='REVERSAL'&&v.voucher_type!=='CLOSING'&&<button className="text-button" onClick={()=>void reverseVoucher(v.id)}>Revertir</button>}{v.status==='REVERSED'&&<span className="voucher-status draft">Revertido</span>}<label className="text-button voucher-attach"><Paperclip size={13}/> {uploadingId===v.id?'Subiendo…':'Adjuntar'}<input type="file" accept=".pdf,.jpg,.jpeg,.png,.webp,application/pdf,image/jpeg,image/png,image/webp" disabled={uploadingId===v.id} onChange={e=>{const file=e.target.files?.[0];void uploadDocument(v.id,file);e.currentTarget.value=''}}/></label><button type="button" className="text-button" onClick={()=>void loadDocuments(v.id)}>Soportes</button></div>{documents[v.id]?.map(doc=><div className="voucher-document" key={doc.id}><span>{doc.file_name} · {(doc.size_bytes/1024).toFixed(0)} KB</span><button type="button" className="text-button" title="Descargar soporte" onClick={()=>void downloadDocument(v.id,doc.id)}><Download size={13}/></button></div>)}</td></tr>)}</tbody></table></div>}
    </section>
  </>
}
