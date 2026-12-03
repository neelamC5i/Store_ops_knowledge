import React, { useState } from 'react'
import { adminApi, errMsg } from '../services/api'
import { useAuth } from '../context/AuthContext'
import Icon from '../components/Icon'
import { Badge, Empty, ErrorState, Modal, Skeleton, fmtTime, initials, useAsync, useToast } from '../components/ui'

function UserModal({ onClose, onSaved }) {
  const toast = useToast(); const [f, setF] = useState({ username: '', full_name: '', password: '', role: 'employee' }); const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  const save = async () => { setBusy(true); setErr(''); try { await adminApi.createUser(f); toast(`User ${f.username} created`); onSaved(); onClose() } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) } }
  return (
    <Modal title="Add user" onClose={onClose} width={460} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn pr" disabled={busy || !f.username || !f.password} onClick={save}>Create user</button></>}>
      <label style={{ marginTop: 0 }}>Full name</label><input className="in" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} />
      <label>Username</label><input className="in" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} />
      <label>Temporary password</label><input className="in" type="password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
      <div className="xs mu" style={{ marginTop: 4 }}>At least 8 characters. The user can change it after signing in.</div>
      <label>Role</label><select className="in" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="employee">Employee</option><option value="admin">Admin</option></select>
      {err && <div className="field-err">{err}</div>}
    </Modal>
  )
}

function ResetModal({ user, onClose }) {
  const toast = useToast(); const [pw, setPw] = useState(''); const [err, setErr] = useState('')
  const save = async () => { try { await adminApi.updateUser(user.id, { password: pw }); toast('Password reset'); onClose() } catch (e) { setErr(errMsg(e)) } }
  return (
    <Modal title={`Reset password · ${user.username}`} onClose={onClose} width={420} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn pr" disabled={pw.length < 8} onClick={save}>Reset password</button></>}>
      <input className="in" type="password" placeholder="New password (min 8 characters)" value={pw} onChange={(e) => setPw(e.target.value)} />{err && <div className="field-err">{err}</div>}
    </Modal>
  )
}

function DocsModal({ user, onClose, onSaved }) {
  const toast = useToast(); const { data, loading } = useAsync(() => adminApi.userDocs(user.id), [user.id]); const [sel, setSel] = useState(null)
  const ids = sel ?? data?.granted_ids ?? []; const restricted = (data?.documents || []).filter((d) => d.access_level === 'restricted')
  const save = async () => { try { await adminApi.setUserDocs(user.id, ids); toast('Access updated'); onSaved(); onClose() } catch (e) { toast(errMsg(e), 'err') } }
  return (
    <Modal title={`Document access · ${user.full_name}`} onClose={onClose} width={520} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn pr" disabled={loading} onClick={save}>Save access</button></>}>
      {loading ? <Skeleton rows={3} /> : user.role === 'admin' ? <div className="mu">Administrators can query every document.</div> : (<>
        <div className="xs mu" style={{ marginBottom: 8 }}>Documents marked “All employees” are available to everyone. Grant access to restricted documents below.</div>
        {!restricted.length && <Empty title="No restricted documents" hint="Mark a document as restricted from the Documents page." />}
        {restricted.map((d) => <div className="li" key={d.id} style={{ alignItems: 'center' }}><div style={{ flex: 1 }}><b>{d.title}</b> <span className="tag">{d.category}</span></div>
          <button className={`sw ${ids.includes(d.id) ? 'on' : ''}`} aria-label={`Toggle ${d.title}`} onClick={() => setSel(ids.includes(d.id) ? ids.filter((x) => x !== d.id) : [...ids, d.id])} /></div>)}
      </>)}
    </Modal>
  )
}

export default function AdminUsers() {
  const toast = useToast(); const { user: me } = useAuth(); const { data, loading, error, reload } = useAsync(() => adminApi.users(), [])
  const [modal, setModal] = useState(null)
  const update = async (u, body, ok) => { try { await adminApi.updateUser(u.id, body); toast(ok); reload(true) } catch (e) { toast(errMsg(e), 'err'); reload(true) } }
  return (
    <div className="pg">
      <div className="ph"><div><h2>Users & access</h2><p>Manage roles and which documents each employee can query.</p></div><button className="btn pr" onClick={() => setModal({ t: 'add' })}><Icon name="plus" />Add user</button></div>
      <div className="card">
        {error && <div style={{ padding: 14 }}><ErrorState message={error} onRetry={reload} /></div>}
        {loading && !data && <Skeleton rows={5} h={20} />}
        {data && <div className="tw"><table><thead><tr><th>User</th><th>Role</th><th>Status</th><th>Last sign-in</th><th>Conversations</th><th>Document access</th><th /></tr></thead>
          <tbody>{data.users.map((u) => (
            <tr key={u.id}>
              <td><div className="row"><div className="av" style={{ width: 30, height: 30, fontSize: 11 }}>{initials(u.full_name)}</div><div><b>{u.full_name}</b>{u.id === me.id && <span className="xs mu"> (you)</span>}<div className="xs mu">{u.username}</div></div></div></td>
              <td><select className="in" style={{ width: 'auto', padding: '4px 8px' }} value={u.role} onChange={(e) => update(u, { role: e.target.value }, 'Role updated')} aria-label={`Role for ${u.username}`}><option value="admin">Admin</option><option value="employee">Employee</option></select></td>
              <td><Badge kind={u.is_active ? 'ok' : 'nu'}>{u.is_active ? 'Active' : 'Disabled'}</Badge></td>
              <td>{fmtTime(u.last_login_at)}</td><td>{u.conversations}</td>
              <td><button className="btn sm" onClick={() => setModal({ t: 'docs', u })}>{u.role === 'admin' ? 'Full access' : 'Manage'}</button></td>
              <td style={{ whiteSpace: 'nowrap' }}>
                <button className="btn sm" onClick={() => setModal({ t: 'reset', u })}>Reset password</button>{' '}
                <button className="btn sm" onClick={() => update(u, { is_active: !u.is_active }, u.is_active ? 'User disabled' : 'User enabled')}>{u.is_active ? 'Disable' : 'Enable'}</button></td>
            </tr>))}</tbody></table></div>}
      </div>
      {modal?.t === 'add' && <UserModal onClose={() => setModal(null)} onSaved={() => reload(true)} />}
      {modal?.t === 'reset' && <ResetModal user={modal.u} onClose={() => setModal(null)} />}
      {modal?.t === 'docs' && <DocsModal user={modal.u} onClose={() => setModal(null)} onSaved={() => reload(true)} />}
    </div>
  )
}
