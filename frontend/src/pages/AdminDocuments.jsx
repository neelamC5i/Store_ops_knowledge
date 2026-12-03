import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { adminApi, errMsg } from '../services/api'
import Icon from '../components/Icon'
import { Badge, Confirm, Empty, ErrorState, Modal, Pagination, Skeleton, Spinner, fmtBytes, useAsync, useDebounced, useToast } from '../components/ui'

const STATUSES = ['All', 'Active', 'Processing', 'Failed', 'Superseded']
const CATS = ['Procedures', 'Promotions', 'Safety']
const ACCEPT = '.pdf,.docx,.txt,.csv'

/* ------------------------------------------------------------------ upload / review */
function UploadModal({ prefill, onClose, onDone }) {
  const toast = useToast(); const [items, setItems] = useState([]); const [over, setOver] = useState(false); const [busy, setBusy] = useState(false); const input = useRef()
  const patch = (id, p) => setItems((xs) => xs.map((x) => (x.id === id ? { ...x, ...p } : x)))
  const patchForm = (id, p) => setItems((xs) => xs.map((x) => (x.id === id ? { ...x, form: { ...x.form, ...p } } : x)))

  const addFiles = async (files) => {
    const batch = [...files].map((file) => ({ id: Math.random().toString(36).slice(2), file, state: 'uploading', title: prefill?.title || file.name.replace(/\.[^.]+$/, '') }))
    setItems((xs) => [...xs, ...batch])
    for (const it of batch) {  // sequential: keeps server load predictable for bulk uploads
      try {
        const { data } = await adminApi.upload(it.file, it.title)
        patch(it.id, { state: 'review', pid: data.pending_id, existing: data.existing_document, draft: data.draft,
          form: { title: data.title, category: data.draft.category, version: data.draft.version, effective_from: data.draft.effective_from, description: data.draft.description, access_level: 'all' } })
      } catch (e) { patch(it.id, { state: 'error', error: errMsg(e) }) }
    }
  }
  const remove = async (it) => {
    if (it.pid && it.state === 'review') { try { await adminApi.reject(it.pid) } catch { /* expired */ } }
    setItems((xs) => xs.filter((x) => x.id !== it.id))
  }
  const cancel = async () => { await Promise.all(items.filter((i) => i.state === 'review').map((i) => adminApi.reject(i.pid).catch(() => {}))); onClose() }
  const ready = items.filter((i) => i.state === 'review')
  const approveAll = async () => {
    setBusy(true); let ok = 0
    for (const it of ready) {
      try { await adminApi.approve(it.pid, { ...it.form, doc_type: it.draft.doc_type }); patch(it.id, { state: 'done' }); ok++ }
      catch (e) { patch(it.id, { state: 'error', error: errMsg(e) }) }
    }
    setBusy(false)
    if (ok) { toast(`${ok} document${ok > 1 ? 's' : ''} accepted and processing`); onDone() }
    if (ok === ready.length) onClose()
  }

  return (
    <Modal title={prefill ? `New version · ${prefill.title}` : 'Upload documents'} onClose={cancel} width={720}
      footer={<><button className="btn" onClick={cancel}>Cancel</button>
        <button className="btn pr" disabled={!ready.length || busy} onClick={approveAll}>{busy ? 'Submitting…' : `Approve & process${ready.length ? ` (${ready.length})` : ''}`}</button></>}>
      <div className={`dz ${over ? 'over' : ''}`} style={{ cursor: 'pointer' }} onClick={() => input.current.click()}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); addFiles(prefill ? [e.dataTransfer.files[0]] : e.dataTransfer.files) }}>
        <Icon name="up" size={22} /><div style={{ marginTop: 8 }}><b>Drag and drop files here</b> or click to browse</div>
        <div className="xs mu">PDF, DOCX, TXT or CSV · bulk upload supported · duplicates are detected automatically</div>
        <input ref={input} type="file" hidden multiple={!prefill} accept={ACCEPT} onChange={(e) => { addFiles(e.target.files); e.target.value = '' }} />
      </div>
      <div style={{ marginTop: 14 }}>
        {items.map((it) => (
          <div className="fcard" key={it.id}>
            <div className="row"><Icon name="file" /><b style={{ flex: 1 }}>{it.file.name}</b><span className="xs mu">{fmtBytes(it.file.size)}</span>
              {it.state === 'uploading' && <><Spinner /><span className="xs mu">Validating…</span></>}
              {it.state === 'done' && <Badge kind="ok">Submitted</Badge>}
              {it.state !== 'uploading' && it.state !== 'done' && <button className="ib" aria-label="Remove" onClick={() => remove(it)}><Icon name="x" /></button>}
            </div>
            {it.state === 'error' && <div className="field-err">{it.error}</div>}
            {it.state === 'review' && (<>
              {it.draft.prompt_injection_suspected && <div className="warn">Suspicious instruction-like content was detected in this file. Review it before approving.</div>}
              {it.draft.low_confidence && <div className="warn">Metadata could not be detected reliably. Please check every field.</div>}
              {it.existing && <div className="warn">A document with this title already exists. Approving creates a new version and supersedes the current one once effective.</div>}
              <div className="f2">
                <div><label>Title</label><input className="in" value={it.form.title} onChange={(e) => patchForm(it.id, { title: e.target.value })} /></div>
                <div><label>Category</label><select className="in" value={it.form.category} onChange={(e) => patchForm(it.id, { category: e.target.value })}>{CATS.map((c) => <option key={c}>{c}</option>)}</select></div>
                <div><label>Version</label><input className="in" value={it.form.version} onChange={(e) => patchForm(it.id, { version: e.target.value })} /></div>
                <div><label>Effective from</label><input type="date" className="in" value={it.form.effective_from} onChange={(e) => patchForm(it.id, { effective_from: e.target.value })} /></div>
              </div>
              <label>Description</label><textarea className="in" rows={2} value={it.form.description} onChange={(e) => patchForm(it.id, { description: e.target.value })} />
              <label>Who can query this document</label>
              <select className="in" value={it.form.access_level} onChange={(e) => patchForm(it.id, { access_level: e.target.value })} disabled={!!it.existing}>
                <option value="all">All employees</option><option value="restricted">Restricted (grant per user)</option>
              </select>
              {it.existing && <div className="xs mu" style={{ marginTop: 4 }}>Access is inherited from the existing document.</div>}
            </>)}
          </div>))}
      </div>
    </Modal>
  )
}

/* ------------------------------------------------------------------ access */
function AccessModal({ row, onClose, onSaved }) {
  const toast = useToast()
  const { data, loading } = useAsync(async () => { const [a, u] = await Promise.all([adminApi.getAccess(row.document_id), adminApi.users()]); return { data: { a: a.data, users: u.data.users.filter((x) => x.role === 'employee') } } }, [row.document_id])
  const [level, setLevel] = useState(null); const [ids, setIds] = useState(null); const [busy, setBusy] = useState(false)
  const lv = level ?? data?.a.access_level; const sel = ids ?? data?.a.user_ids ?? []
  const toggle = (id) => setIds(sel.includes(id) ? sel.filter((x) => x !== id) : [...sel, id])
  const save = async () => { setBusy(true); try { await adminApi.setAccess(row.document_id, { access_level: lv, user_ids: sel }); toast('Access updated'); onSaved(); onClose() } catch (e) { toast(errMsg(e), 'err') } finally { setBusy(false) } }
  return (
    <Modal title={`Access · ${row.title}`} onClose={onClose} width={520} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn pr" disabled={busy || loading} onClick={save}>Save access</button></>}>
      {loading ? <Skeleton rows={3} /> : (<>
        <label style={{ marginTop: 0 }}><input type="radio" checked={lv === 'all'} onChange={() => setLevel('all')} /> All employees can query this document</label>
        <label><input type="radio" checked={lv === 'restricted'} onChange={() => setLevel('restricted')} /> Restricted to selected employees</label>
        <div className="xs mu">Administrators can always query every document.</div>
        {lv === 'restricted' && (
          <div style={{ marginTop: 12 }}>
            {data.users.length === 0 && <Empty title="No employees yet" />}
            {data.users.map((u) => <div className="li" key={u.id} style={{ alignItems: 'center' }}><div style={{ flex: 1 }}><b>{u.full_name}</b> <span className="xs mu">{u.username}</span></div>
              <button className={`sw ${sel.includes(u.id) ? 'on' : ''}`} aria-label={`Toggle ${u.username}`} onClick={() => toggle(u.id)} /></div>)}
          </div>)}
      </>)}
    </Modal>
  )
}

/* ------------------------------------------------------------------ page */
export default function AdminDocuments() {
  const toast = useToast(); const [sp, setSp] = useSearchParams()
  const [status, setStatus] = useState(sp.get('status') || 'All'); const [category, setCategory] = useState('')
  const [search, setSearch] = useState(sp.get('search') || ''); const q = useDebounced(search)
  const [sort, setSort] = useState('created_at'); const [order, setOrder] = useState('desc'); const [page, setPage] = useState(1)
  const [upload, setUpload] = useState(sp.get('upload') ? {} : null); const [access, setAccess] = useState(null); const [del, setDel] = useState(null)
  const limit = 8

  const { data, loading, error, reload } = useAsync(() => adminApi.documents({ status: status === 'All' ? undefined : status, category: category || undefined, search: q || undefined, sort, order, page, limit }), [status, category, q, sort, order, page])
  useEffect(() => { if (sp.get('upload')) setSp({}, { replace: true }) }, [])  // eslint-disable-line
  useEffect(() => { setPage(1) }, [status, category, q])

  // Poll while anything is still being processed (real status from the server).
  const busy = data?.documents.some((d) => d.status === 'Processing' || d.status === 'Pending')
  useEffect(() => { if (!busy) return undefined; const t = setInterval(() => reload(true), 3000); return () => clearInterval(t) }, [busy, reload])

  const th = (key, label) => <th className="s" onClick={() => { if (sort === key) setOrder(order === 'asc' ? 'desc' : 'asc'); else { setSort(key); setOrder('asc') } }}>{label}{sort === key ? (order === 'asc' ? ' ▲' : ' ▼') : ''}</th>
  const act = useCallback(async (fn, ok) => { try { await fn(); toast(ok); reload(true) } catch (e) { toast(errMsg(e), 'err') } }, [reload, toast])

  return (
    <div className="pg">
      <div className="ph"><div><h2>Documents</h2><p>Upload, version and control access to knowledge documents.</p></div>
        <button className="btn pr" onClick={() => setUpload({})}><Icon name="up" />Upload documents</button></div>
      <div className="card">
        <div className="tb">
          <input className="in" placeholder="Search by title…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search documents" />
          {STATUSES.map((s) => <button key={s} className={`chip ${status === s ? 'on' : ''}`} onClick={() => setStatus(s)}>{s}</button>)}
          <select className="in" value={category} onChange={(e) => setCategory(e.target.value)} aria-label="Category"><option value="">All categories</option>{CATS.map((c) => <option key={c}>{c}</option>)}</select>
        </div>
        {error && <div style={{ padding: 14 }}><ErrorState message={error} onRetry={reload} /></div>}
        {loading && !data && <Skeleton rows={6} h={18} />}
        {data && (data.documents.length === 0
          ? <Empty title="No documents found" hint={search || status !== 'All' || category ? 'Try changing your filters.' : 'Upload your first document to build the knowledge base.'} action={<button className="btn pr" onClick={() => setUpload({})}>Upload documents</button>} />
          : <div className="tw"><table><thead><tr>{th('title', 'Document')}{th('category', 'Category')}{th('version', 'Version')}{th('status', 'Status')}{th('effective_from', 'Effective from')}<th>Access</th>{th('query_count', 'Cited')}<th /></tr></thead>
            <tbody>{data.documents.map((d) => (
              <tr key={d.id}>
                <td><div className="row"><div className="ic" style={{ width: 32, height: 32, borderRadius: 8, background: 'var(--l2)', color: 'var(--p)', display: 'grid', placeItems: 'center' }}><Icon name="file" /></div>
                  <div><b>{d.title}</b><div className="xs mu">{d.type} · {fmtBytes(d.file_size)} · {d.chunk_count} chunks · {d.uploaded_by || 'unknown'}</div></div></div></td>
                <td><span className="tag">{d.category}</span></td><td>{d.version}</td>
                <td><Badge>{d.status}</Badge>{d.status === 'Processing' && <> <Spinner /></>}{d.error_message && <div className="xs" style={{ color: 'var(--er)', maxWidth: 240 }}>{d.error_message}</div>}</td>
                <td>{d.effective_from}</td>
                <td>{d.access_level === 'all' ? 'All employees' : `Restricted (${d.granted_users})`}</td><td>{d.query_count}</td>
                <td style={{ whiteSpace: 'nowrap' }}>
                  <button className="ib" title="Download original" onClick={() => act(() => adminApi.download(d.id, `${d.title}_${d.version}.${d.type.toLowerCase()}`), 'Download started')}><Icon name="dl" /></button>
                  <button className="ib" title="Upload new version" onClick={() => setUpload({ title: d.title })}><Icon name="rf" /></button>
                  <button className="ib" title="Manage access" onClick={() => setAccess(d)}><Icon name="lock" /></button>
                  {d.status === 'Failed' && <button className="btn sm" onClick={() => act(() => adminApi.retry(d.id), 'Processing restarted')}>Retry</button>}
                  <button className="ib" title="Delete" onClick={() => setDel(d)}><Icon name="trash" /></button>
                </td></tr>))}</tbody></table></div>)}
        {data && <Pagination page={page} limit={limit} total={data.total} onPage={setPage} />}
      </div>
      {upload && <UploadModal prefill={upload.title ? upload : null} onClose={() => setUpload(null)} onDone={() => reload(true)} />}
      {access && <AccessModal row={access} onClose={() => setAccess(null)} onSaved={() => reload(true)} />}
      {del && (
        <Modal title="Delete document" onClose={() => setDel(null)} width={500} footer={<button className="btn" onClick={() => setDel(null)}>Cancel</button>}>
          <p><b>{del.title}</b> {del.version}: its indexed content is removed from the knowledge base and answers will no longer cite it. This is recorded in the audit log.</p>
          <div className="row" style={{ marginTop: 16, flexWrap: 'wrap' }}>
            <button className="btn dg" onClick={() => act(() => adminApi.deleteVersion(del.id), 'Version deleted').then(() => setDel(null))}>Delete this version only</button>
            <button className="btn pr" style={{ background: 'var(--er)', borderColor: 'var(--er)' }} onClick={() => act(() => adminApi.deleteDocument(del.document_id), 'Document deleted').then(() => setDel(null))}>Delete document and all versions</button>
          </div>
        </Modal>)}
    </div>
  )
}
