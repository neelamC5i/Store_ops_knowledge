import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { adminApi, errMsg } from '../services/api'
import Icon from '../components/Icon'
import { HBars, LineChart } from '../components/Charts'
import { Empty, ErrorState, Skeleton, fmtTime, useAsync, useToast } from '../components/ui'

const Kpi = ({ title, value, note, icon, bad }) => (
  <div className="card kpi"><div className="t">{title}<Icon name={icon} /></div><div className="v">{value}</div><div className={`d ${bad ? 'bad' : ''}`}>{note}</div></div>
)
const pct = (v) => (v == null ? 'No data yet' : `${v > 0 ? '+' : ''}${v}% vs previous period`)

export default function AdminDashboard() {
  const [days, setDays] = useState(14); const nav = useNavigate(); const toast = useToast()
  const { data, loading, error, reload } = useAsync(() => adminApi.dashboard(days), [days])
  const events = useAsync(() => adminApi.audit({ limit: 4 }), [])
  const retry = async (id) => { try { await adminApi.retry(id); toast('Processing restarted'); setTimeout(() => reload(true), 1500) } catch (e) { toast(errMsg(e), 'err') } }

  return (
    <div className="pg">
      <div className="ph">
        <div><h2>System overview</h2><p>Knowledge base health and usage across the organization.</p></div>
        <div className="row">
          <select className="in" style={{ width: 'auto' }} value={days} onChange={(e) => setDays(+e.target.value)} aria-label="Period">
            <option value={7}>Last 7 days</option><option value={14}>Last 14 days</option><option value={30}>Last 30 days</option><option value={90}>Last 90 days</option>
          </select>
          <button className="btn pr" onClick={() => nav('/documents?upload=1')}><Icon name="up" />Upload document</button>
        </div>
      </div>
      {error && <ErrorState message={error} onRetry={reload} />}
      {loading && !data && <div className="card"><Skeleton rows={5} h={22} /></div>}
      {data && (<>
        <div className="grid g4">
          <Kpi title="Total documents" value={data.documents.total} note={`${data.documents.added_30d} added in last 30 days`} icon="doc" />
          <Kpi title="Processed successfully" value={data.documents.processed} note={data.documents.success_rate == null ? 'No documents yet' : `${data.documents.success_rate}% success rate`} icon="check" />
          <Kpi title="Failed / needs attention" value={data.documents.failed} note={data.documents.failed ? 'Review error details below' : 'All clear'} icon="alert" bad={data.documents.failed > 0} />
          <Kpi title={`Queries (${days} days)`} value={data.queries.total} note={pct(data.queries.change_pct)} icon="chat" />
        </div>
        <div className="grid g4" style={{ marginTop: 16 }}>
          <Kpi title="Active users" value={data.active_users} note={`in the last ${days} days`} icon="users" />
          <Kpi title="Answered with citations" value={data.queries.refusal_rate == null ? '—' : `${(100 - data.queries.refusal_rate).toFixed(1)}%`} note={data.queries.refusal_rate == null ? 'No queries yet' : `${data.queries.refusal_rate}% refused (no evidence)`} icon="check" />
          <Kpi title="Helpful ratings" value={data.queries.helpful_pct == null ? '—' : `${data.queries.helpful_pct}%`} note={`${data.queries.rated} answers rated`} icon="like" />
          <Kpi title="Documents in processing" value={data.processing.length} note={data.processing.length ? 'Ingestion in progress' : 'Queue is empty'} icon="clk" />
        </div>
        <div className="grid g2" style={{ marginTop: 16 }}>
          <div className="card cp"><div className="ch"><h3>Query volume</h3><span>All users</span></div>
            {data.queries.total === 0 ? <Empty title="No queries in this period" hint="Query activity will appear here." /> : <LineChart data={data.series} />}</div>
          <div className="card cp"><div className="ch"><h3>Citations by category</h3><span>{days} days</span></div>
            {data.by_category.length ? <HBars items={data.by_category} /> : <Empty title="No cited answers yet" />}</div>
        </div>
        <div className="grid g22" style={{ marginTop: 16 }}>
          <div className="card cp"><div className="ch"><h3>Most queried documents</h3><span>Answers citing</span></div>
            {data.top_documents.length ? <HBars items={data.top_documents} labelKey="title" /> : <Empty title="No document usage yet" />}
            {data.top_users.length > 0 && (<><div className="ch" style={{ marginTop: 18 }}><h3>Most active users</h3></div>
              {data.top_users.map((u) => <div className="li" key={u.username}><div style={{ flex: 1 }}>{u.username}</div><b>{u.queries}</b></div>)}</>)}
          </div>
          <div className="card cp">
            <div className="ch"><h3>Processing attention</h3><span>{data.failed.length} failed · {data.processing.length} in progress</span></div>
            {!data.failed.length && !data.processing.length && <Empty title="Nothing needs attention" />}
            {data.failed.map((f) => (
              <div className="li" key={f.version_id}><div className="ic" style={{ background: 'var(--erb)', color: 'var(--er)' }}><Icon name="x" /></div>
                <div style={{ flex: 1 }}><b>{f.title} {f.version}</b><div className="xs mu">{f.error_message || 'Processing failed'}</div></div>
                <button className="btn sm" onClick={() => retry(f.version_id)}>Retry</button></div>))}
            {data.processing.map((p) => (
              <div className="li" key={p.version_id}><div className="ic" style={{ background: 'var(--wab)', color: 'var(--wa)' }}><Icon name="clk" /></div>
                <div style={{ flex: 1 }}><b>{p.title} {p.version}</b><div className="xs mu">Being processed…</div></div></div>))}
            <div className="ch" style={{ marginTop: 14 }}><h3>Recent activity</h3><a className="xs" href="/audit" onClick={(e) => { e.preventDefault(); nav('/audit') }} style={{ color: 'var(--p)' }}>View audit log</a></div>
            {events.data?.events?.map((a) => (
              <div className="li" key={a.id}><div style={{ flex: 1 }}><b>{a.username || 'system'}</b> · {a.action}<div className="xs mu">{a.detail}</div></div><span className="xs mu">{fmtTime(a.ts)}</span></div>))}
          </div>
        </div>
      </>)}
    </div>
  )
}
