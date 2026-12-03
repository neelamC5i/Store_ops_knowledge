import React, { useEffect, useState } from 'react'
import { adminApi, errMsg } from '../services/api'
import Icon from '../components/Icon'
import { Badge, Empty, ErrorState, Pagination, Skeleton, fmtTime, useAsync, useDebounced, useToast } from '../components/ui'

const FILTERS = [['All', {}], ['Failed / denied', { result: 'failed' }], ['Uploads', { action: 'Upload' }], ['Access changes', { action: 'Changed access' }], ['Sign-ins', { action: 'Sign' }]]

export default function AdminAudit() {
  const toast = useToast(); const [f, setF] = useState(0); const [search, setSearch] = useState(''); const q = useDebounced(search); const [page, setPage] = useState(1); const limit = 15
  useEffect(() => setPage(1), [f, q])
  const { data, loading, error, reload } = useAsync(() => adminApi.audit({ search: q || undefined, page, limit, ...FILTERS[f][1] }), [f, q, page])
  const exportCsv = async () => {
    try {
      const { data: d } = await adminApi.audit({ search: q || undefined, page: 1, limit: 100, ...FILTERS[f][1] })
      const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`
      const csv = ['time,user,action,detail,result,ip', ...d.events.map((e) => [e.ts, e.username, e.action, e.detail, e.result, e.ip].map(esc).join(','))].join('\n')
      const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' })); a.download = 'audit-log.csv'; a.click()
    } catch (e) { toast(errMsg(e), 'err') }
  }
  return (
    <div className="pg">
      <div className="ph"><div><h2>Audit log</h2><p>Record of security-relevant and administrative events.</p></div><button className="btn" onClick={exportCsv}><Icon name="dl" />Export CSV</button></div>
      <div className="card">
        <div className="tb"><input className="in" placeholder="Search user, action or detail…" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search audit log" />
          {FILTERS.map(([l], i) => <button key={l} className={`chip ${f === i ? 'on' : ''}`} onClick={() => setF(i)}>{l}</button>)}</div>
        {error && <div style={{ padding: 14 }}><ErrorState message={error} onRetry={reload} /></div>}
        {loading && !data && <Skeleton rows={6} />}
        {data && (data.events.length === 0 ? <Empty title="No events match" /> :
          <div className="tw"><table><thead><tr><th>Time</th><th>User</th><th>Action</th><th>Detail</th><th>Result</th></tr></thead>
            <tbody>{data.events.map((e) => <tr key={e.id}><td className="mu">{fmtTime(e.ts)}</td><td><b>{e.username || '—'}</b></td><td>{e.action}</td><td className="mu" style={{ maxWidth: 420 }}>{e.detail}</td>
              <td><Badge kind={e.result === 'success' ? 'ok' : 'er'}>{e.result === 'success' ? 'Success' : 'Failed'}</Badge></td></tr>)}</tbody></table></div>)}
        {data && <Pagination page={page} limit={limit} total={data.total} onPage={setPage} />}
      </div>
    </div>
  )
}
