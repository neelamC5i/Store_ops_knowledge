import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { errMsg } from '../services/api'

export default function LoginPage() {
  const { login } = useAuth(); const nav = useNavigate()
  const [u, setU] = useState(''); const [p, setP] = useState(''); const [err, setErr] = useState(''); const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault(); setErr(''); setBusy(true)
    try { const user = await login(u.trim(), p); nav(user.role === 'admin' ? '/dashboard' : '/home', { replace: true }) }
    catch (ex) { setErr(errMsg(ex, 'Sign-in failed')) } finally { setBusy(false) }
  }
  return (
    <div id="login">
      <div className="lv">
        <div className="brand"><div className="logo">C5</div>C5i</div>
        <div><h1>Store Operations Knowledge Assistant</h1><p>Trusted answers on procedures, promotions and safety, with versioned sources and citations for every response.</p></div>
        <div className="xs" style={{ color: 'var(--l)' }}>Authorized users only. Activity is logged.</div>
      </div>
      <div className="lf">
        <form onSubmit={submit}>
          <h2 style={{ fontSize: 22 }}>Sign in</h2><p className="mu" style={{ marginTop: 4 }}>Use your organization credentials.</p>
          <label htmlFor="u">Username</label><input id="u" className="in" autoFocus autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} required />
          <label htmlFor="p">Password</label><input id="p" className="in" type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} required />
          {err && <div className="field-err" role="alert">{err}</div>}
          <button className="btn pr" disabled={busy || !u || !p} style={{ width: '100%', justifyContent: 'center', marginTop: 20, padding: 10 }}>{busy ? 'Signing in…' : 'Sign in'}</button>
        </form>
      </div>
    </div>
  )
}
