import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { chatApi } from '../services/api'
import Icon from '../components/Icon'
import { Empty, ErrorState, Skeleton, fmtTime, useAsync } from '../components/ui'

const greet = () => { const h = new Date().getHours(); return h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening' }

export default function EmployeeHome() {
  const { user } = useAuth(); const nav = useNavigate(); const [q, setQ] = useState('')
  const stats = useAsync(() => chatApi.stats(), [])
  const sug = useAsync(() => chatApi.suggestions(), [])
  const convs = useAsync(() => chatApi.conversations(), [])
  const ask = (text) => { if (text.trim()) nav('/assistant', { state: { ask: text.trim() } }) }
  const s = stats.data

  return (
    <div className="pg">
      <div className="ph"><div><h2>{greet()}, {user.full_name.split(' ')[0]}</h2><p>Ask a question, or pick up where you left off.</p></div></div>
      <div className="card cp" style={{ background: 'var(--l2)', borderColor: 'var(--l)' }}>
        <h3 style={{ fontSize: 16 }}>What do you need to know today?</h3>
        <div className="cb" style={{ marginTop: 12 }}>
          <textarea rows={1} placeholder="Ask about procedures, promotions or safety…" value={q} onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(q) } }} aria-label="Ask a question" />
          <button className="btn pr sm" onClick={() => ask(q)} disabled={!q.trim()}><Icon name="send" />Ask</button>
        </div>
        {sug.data?.suggestions?.length > 0 && <div className="sg">{sug.data.suggestions.map((t) => <button key={t} onClick={() => ask(t)}>{t}</button>)}</div>}
      </div>
      <div className="grid g3" style={{ marginTop: 16 }}>
        {stats.error ? <ErrorState message={stats.error} onRetry={stats.reload} /> : (<>
          <div className="card kpi"><div className="t">Questions asked (you)<Icon name="chat" /></div><div className="v">{s ? s.questions_30d : '…'}</div><div className="d">Last 30 days</div></div>
          <div className="card kpi"><div className="t">Answers rated helpful<Icon name="like" /></div><div className="v">{s ? (s.helpful_pct == null ? '—' : `${s.helpful_pct}%`) : '…'}</div><div className="d">{s ? `${s.helpful} of ${s.rated} rated` : ''}</div></div>
          <div className="card kpi"><div className="t">Conversations<Icon name="clk" /></div><div className="v">{s ? s.conversations_30d : '…'}</div><div className="d">Last 30 days</div></div>
        </>)}
      </div>
      <div className="card cp" style={{ marginTop: 16 }}>
        <div className="ch"><h3>Recent conversations</h3><a className="xs" href="/assistant" style={{ color: 'var(--p)' }} onClick={(e) => { e.preventDefault(); nav('/assistant') }}>Open assistant</a></div>
        {convs.loading && <Skeleton rows={3} />}
        {convs.error && <ErrorState message={convs.error} onRetry={convs.reload} />}
        {convs.data && !convs.data.conversations.length && <Empty title="No conversations yet" hint="Ask your first question above." />}
        {convs.data?.conversations.slice(0, 5).map((c) => (
          <div className="li" key={c.id} style={{ cursor: 'pointer' }} onClick={() => nav('/assistant', { state: { open: c.id } })}>
            <div className="ic"><Icon name="chat" /></div>
            <div style={{ flex: 1 }}><b>{c.title}</b><div className="xs mu">{c.message_count} messages · {fmtTime(c.updated_at)}</div></div>
          </div>))}
      </div>
    </div>
  )
}
