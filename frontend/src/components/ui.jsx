import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import Icon from './Icon'
import { errMsg } from '../services/api'

/* ---------- toasts ---------- */
const ToastCtx = createContext(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastProvider({ children }) {
  const [items, setItems] = useState([])
  const push = useCallback((message, kind = 'ok') => {
    const id = Math.random()
    setItems((x) => [...x, { id, message, kind }])
    setTimeout(() => setItems((x) => x.filter((i) => i.id !== id)), 3500)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div id="toasts" role="status" aria-live="polite">
        {items.map((t) => <div key={t.id} className="toast" style={t.kind === 'err' ? { background: 'var(--er)' } : null}>{t.message}</div>)}
      </div>
    </ToastCtx.Provider>
  )
}

/* ---------- data loading hook ---------- */
export function useAsync(fn, deps = []) {
  const [state, setState] = useState({ data: null, loading: true, error: null })
  const run = useCallback(async (silent = false) => {
    if (!silent) setState((s) => ({ ...s, loading: true, error: null }))
    try { const r = await fn(); setState({ data: r.data, loading: false, error: null }) }
    catch (e) { setState((s) => ({ ...s, loading: false, error: errMsg(e) })) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(() => { run() }, [run])
  return { ...state, reload: run }
}

/* ---------- small components ---------- */
const BADGE = { Active: 'ok', Processing: 'wa', Pending: 'wa', Failed: 'er', Superseded: 'nu', Success: 'ok' }
export const Badge = ({ kind, children }) => <span className={`b ${kind || BADGE[children] || 'nu'}`}>{children}</span>
export const Spinner = () => <span className="spin" aria-label="Loading" />

export function Modal({ title, onClose, children, footer, width }) {
  useEffect(() => {
    const h = (e) => e.key === 'Escape' && onClose()
    document.addEventListener('keydown', h); return () => document.removeEventListener('keydown', h)
  }, [onClose])
  return (
    <div className="ov show" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="md" role="dialog" aria-modal="true" aria-label={title} style={width ? { width } : null}>
        <div className="hd"><b>{title}</b><button className="ib" onClick={onClose} aria-label="Close"><Icon name="x" /></button></div>
        <div className="bd">{children}</div>
        {footer && <div className="ft">{footer}</div>}
      </div>
    </div>
  )
}

export function Confirm({ title, message, confirmLabel = 'Delete', danger = true, onConfirm, onClose }) {
  const [busy, setBusy] = useState(false)
  return (
    <Modal title={title} onClose={onClose} width={460} footer={<>
      <button className="btn" onClick={onClose}>Cancel</button>
      <button className="btn pr" style={danger ? { background: 'var(--er)', borderColor: 'var(--er)' } : null} disabled={busy}
        onClick={async () => { setBusy(true); try { await onConfirm() } finally { setBusy(false) } }}>{busy ? 'Working…' : confirmLabel}</button>
    </>}>{message}</Modal>
  )
}

export const Empty = ({ title, hint, action }) => <div className="empty"><b>{title}</b>{hint}{action && <div style={{ marginTop: 12 }}>{action}</div>}</div>
export const ErrorState = ({ message, onRetry }) => (
  <div className="errbox"><span>{message}</span>{onRetry && <button className="btn sm" onClick={() => onRetry()}>Retry</button>}</div>
)
export const Skeleton = ({ rows = 4, h = 14 }) => (
  <div style={{ padding: 18, display: 'grid', gap: 12 }}>{Array.from({ length: rows }, (_, i) => <div key={i} className="sk" style={{ height: h, width: `${90 - i * 9}%` }} />)}</div>
)

export function Pagination({ page, limit, total, onPage }) {
  const pages = Math.max(1, Math.ceil(total / limit))
  const from = total ? (page - 1) * limit + 1 : 0
  return (
    <div className="pgn">
      <span>Showing {from}–{Math.min(page * limit, total)} of {total}</span>
      <div className="row">
        <button className="btn sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <span>Page {page} of {pages}</span>
        <button className="btn sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>
  )
}

export function useDebounced(value, ms = 300) {
  const [v, setV] = useState(value)
  const t = useRef()
  useEffect(() => { clearTimeout(t.current); t.current = setTimeout(() => setV(value), ms); return () => clearTimeout(t.current) }, [value, ms])
  return v
}

export const initials = (name = '') => name.split(/\s+/).filter(Boolean).slice(0, 2).map((x) => x[0]).join('').toUpperCase() || '?'
export const fmtBytes = (n) => (n == null ? '' : n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`)
export const fmtTime = (s) => {
  if (!s) return '—'
  const d = new Date(s.replace(' ', 'T') + 'Z')
  return Number.isNaN(d.getTime()) ? s : d.toLocaleString([], { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}
