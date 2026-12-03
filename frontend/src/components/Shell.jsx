import React, { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { adminApi, authApi, errMsg } from '../services/api'
import Icon from './Icon'
import { Modal, initials, useToast } from './ui'

const NAV = {
  admin: [['/dashboard', 'dash', 'Dashboard'], ['/assistant', 'chat', 'Ask Assistant'], ['/documents', 'doc', 'Documents'], ['/users', 'users', 'Users & Access'], ['/audit', 'log', 'Audit Log']],
  employee: [['/home', 'home', 'Home'], ['/assistant', 'chat', 'Ask Assistant']],
}

function PasswordModal({ onClose }) {
  const toast = useToast()
  const [f, setF] = useState({ cur: '', next: '', again: '' }); const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  const submit = async () => {
    if (f.next.length < 8) return setErr('New password must be at least 8 characters')
    if (f.next !== f.again) return setErr('Passwords do not match')
    setBusy(true)
    try { await authApi.changePassword(f.cur, f.next); toast('Password updated'); onClose() } catch (e) { setErr(errMsg(e)) } finally { setBusy(false) }
  }
  return (
    <Modal title="Change password" onClose={onClose} width={440} footer={<><button className="btn" onClick={onClose}>Cancel</button><button className="btn pr" disabled={busy} onClick={submit}>Update password</button></>}>
      <label style={{ marginTop: 0 }}>Current password</label><input className="in" type="password" value={f.cur} onChange={(e) => setF({ ...f, cur: e.target.value })} />
      <label>New password</label><input className="in" type="password" value={f.next} onChange={(e) => setF({ ...f, next: e.target.value })} />
      <label>Confirm new password</label><input className="in" type="password" value={f.again} onChange={(e) => setF({ ...f, again: e.target.value })} />
      {err && <div className="field-err">{err}</div>}
    </Modal>
  )
}

function Bell() {
  const [open, setOpen] = useState(false); const [items, setItems] = useState([]); const nav = useNavigate()
  const load = () => adminApi.dashboard(14).then((r) => setItems(r.data.failed.map((f) => ({ ...f, kind: 'failed' })))).catch(() => {})
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t) }, [])
  return (
    <div style={{ position: 'relative' }}>
      <button className="ib" aria-label="Notifications" onClick={() => { setOpen(!open); load() }}>
        <Icon name="bell" />{items.length > 0 && <span className="dot" />}
      </button>
      {open && (
        <div className="menu show bell-list" style={{ width: 320 }}>
          <div className="note"><b>Notifications</b></div>
          {items.length === 0 && <div className="note">No documents need attention.</div>}
          {items.map((i) => (
            <button key={i.version_id} className="nav" style={{ alignItems: 'flex-start' }} onClick={() => { setOpen(false); nav('/documents?status=Failed') }}>
              <span style={{ color: 'var(--er)' }}><Icon name="alert" /></span>
              <span><b>{i.title} {i.version}</b><div className="xs mu">Processing failed. {i.error_message}</div></span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export default function Shell() {
  const { user, logout, isAdmin } = useAuth()
  const nav = useNavigate(); const loc = useLocation()
  const [menu, setMenu] = useState(false); const [pw, setPw] = useState(false); const [q, setQ] = useState('')
  useEffect(() => { setMenu(false) }, [loc.pathname])
  const search = (e) => {
    if (e.key !== 'Enter' || !q.trim()) return
    nav(`${isAdmin ? '/documents' : '/assistant'}?search=${encodeURIComponent(q.trim())}`)
  }
  return (
    <div id="shell">
      <aside>
        <div className="brand"><div className="logo">C5</div><span>Knowledge Assistant</span></div>
        <div className="sec">{isAdmin ? 'Administration' : 'Workspace'}</div>
        {NAV[user.role].map(([to, icon, label]) => (
          <NavLink key={to} to={to} className={({ isActive }) => `nav ${isActive ? 'on' : ''}`}><Icon name={icon} /><span className="nl">{label}</span></NavLink>
        ))}
      </aside>
      <div className="main">
        <header>
          <div className="gs"><Icon name="search" />
            <input className="in" placeholder={isAdmin ? 'Search documents…' : 'Search your conversations…'} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={search} aria-label="Global search" />
          </div>
          <div className="sp" />
          {isAdmin && <Bell />}
          <div className="user" onClick={() => setMenu(!menu)} role="button" tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && setMenu(!menu)}>
            <div className="av">{initials(user.full_name)}</div>
            <div><b>{user.full_name}</b><small>{isAdmin ? 'Administrator' : 'Employee'}</small></div>
            {menu && (
              <div className="menu show" onClick={(e) => e.stopPropagation()}>
                <button className="nav" onClick={() => { setMenu(false); setPw(true) }}><Icon name="lock" />Change password</button>
                <hr />
                <button className="nav" onClick={async () => { await logout(); nav('/login') }}>Sign out</button>
              </div>
            )}
          </div>
        </header>
        <div id="view"><Outlet /></div>
      </div>
      {pw && <PasswordModal onClose={() => setPw(false)} />}
    </div>
  )
}
