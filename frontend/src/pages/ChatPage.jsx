import React, { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { chatApi, errMsg } from '../services/api'
import Icon from '../components/Icon'
import { Confirm, ErrorState, Skeleton, fmtTime, useAsync, useToast } from '../components/ui'

/* Minimal, safe renderer for **bold**, "- " bullets and "1." lists (no raw HTML injection). */
const inline = (t) => t.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith('**') && p.endsWith('**') ? <b key={i}>{p.slice(2, -2)}</b> : p))
function Rich({ text }) {
  const out = []; let list = null
  const flush = () => { if (list) { out.push(list.ordered ? <ol key={out.length}>{list.items}</ol> : <ul key={out.length}>{list.items}</ul>); list = null } }
  text.split('\n').forEach((line, i) => {
    const b = line.match(/^\s*[-*•]\s+(.*)/); const n = line.match(/^\s*\d+[.)]\s+(.*)/)
    if (b || n) { const ordered = !!n; if (!list || list.ordered !== ordered) { flush(); list = { ordered, items: [] } } list.items.push(<li key={i}>{inline((b || n)[1])}</li>) }
    else { flush(); if (line.trim()) out.push(<p key={i}>{inline(line)}</p>) }
  })
  flush(); return <>{out}</>
}

function Message({ m, last, busy, onFeedback, onRegenerate, onRetry }) {
  const toast = useToast()
  if (m.role === 'user') return <div className="m u"><div className="bub">{m.text}</div></div>
  return (
    <div className="m a"><div className="av">C5</div>
      <div className="bub" style={{ flex: 1 }}>
        {m.error ? <div className="errbox"><span>{m.error}</span><button className="btn sm" onClick={onRetry}>Try again</button></div>
          : m.is_refusal ? <div className="refuse"><b>I couldn’t find this in the available documents.</b><div className="xs" style={{ marginTop: 4 }}>{m.text}</div></div>
          : <>
            {!m.text && m.streaming ? <div className="sk" style={{ width: '60%' }} /> : <div className={`ans ${m.streaming ? 'cur-wrap' : ''}`}><Rich text={m.text || ''} />{m.streaming && <span className="cur" />}</div>}
            {!m.streaming && m.confidence != null && (
              <div className="conf" style={{ marginTop: 6 }}><span className={`b ${m.confidence >= 0.75 ? 'ok' : 'wa'}`} style={{ padding: '1px 8px' }}>Confidence {Math.round(m.confidence * 100)}%</span><span>Based on {m.citations?.length || 0} source{m.citations?.length === 1 ? '' : 's'}</span></div>)}
            {!m.streaming && m.citations?.map((c, i) => (
              <div className="cite" key={i}><div className="n">{i + 1}</div>
                <div style={{ flex: 1 }}><b>{c.document_title}</b> <span className="mu">{c.version}{c.section ? ` · ${c.section}` : ''}{c.effective_from ? ` · effective ${c.effective_from}` : ''}</span></div>
                {c.page != null && <span className="tag">p. {c.page}</span>}<span className="xs mu">{Math.round(c.confidence * 100)}% match</span></div>))}
          </>}
        {!m.streaming && !m.error && m.id && (
          <div className="acts">
            {!m.is_refusal && <>
              <button className={`ib ${m.helpful === true ? 'on' : ''}`} title="Helpful" aria-label="Helpful" onClick={() => onFeedback(m, true)}><Icon name="like" /></button>
              <button className={`ib ${m.helpful === false ? 'on' : ''}`} title="Not helpful" aria-label="Not helpful" onClick={() => onFeedback(m, false)}><Icon name="dislike" /></button>
              <button className="ib" title="Copy" aria-label="Copy" onClick={() => navigator.clipboard.writeText(m.text).then(() => toast('Copied to clipboard'), () => toast('Copy failed', 'err'))}><Icon name="cp" /></button></>}
            {last && !busy && <button className="ib" title="Regenerate" aria-label="Regenerate" onClick={onRegenerate}><Icon name="rf" /></button>}
          </div>)}
      </div>
    </div>
  )
}

export default function ChatPage() {
  const { isAdmin } = useAuth(); const toast = useToast(); const nav = useNavigate(); const loc = useLocation(); const [sp] = useSearchParams()
  const [activeId, setActiveId] = useState(null); const [msgs, setMsgs] = useState([]); const [input, setInput] = useState('')
  const [asOf, setAsOf] = useState(''); const [busy, setBusy] = useState(false); const [loadingMsgs, setLoadingMsgs] = useState(false); const [del, setDel] = useState(null)
  const search = sp.get('search') || ''; const scroller = useRef(); const abort = useRef(); const started = useRef(false)
  const convs = useAsync(() => chatApi.conversations(search), [search]); const sug = useAsync(() => chatApi.suggestions(), [])

  useEffect(() => { scroller.current?.scrollTo({ top: scroller.current.scrollHeight }) }, [msgs])
  useEffect(() => () => abort.current?.abort(), [])

  const open = useCallback(async (id) => {
    setActiveId(id); setLoadingMsgs(true)
    try { const { data } = await chatApi.messages(id); setMsgs(data.messages) } catch (e) { toast(errMsg(e), 'err') } finally { setLoadingMsgs(false) }
  }, [toast])
  const fresh = () => { abort.current?.abort(); setActiveId(null); setMsgs([]); setBusy(false) }

  const send = useCallback(async (question, cid = activeId) => {
    const q = question.trim(); if (!q || busy) return
    setInput(''); setBusy(true)
    setMsgs((m) => [...m, { role: 'user', text: q }, { role: 'assistant', text: '', streaming: true }])
    const patchLast = (p) => setMsgs((m) => m.map((x, i) => (i === m.length - 1 ? { ...x, ...(typeof p === 'function' ? p(x) : p) } : x)))
    abort.current = new AbortController()
    try {
      await chatApi.askStream({ question: q, conversationId: cid, asOfDate: asOf || null, signal: abort.current.signal }, (ev) => {
        if (ev.type === 'meta') setActiveId(ev.conversation_id)
        else if (ev.type === 'token') patchLast((x) => ({ text: x.text + ev.data }))
        else if (ev.type === 'citations') patchLast({ citations: ev.data })
        else if (ev.type === 'confidence') patchLast({ confidence: ev.data })
        else if (ev.type === 'refusal') patchLast({ is_refusal: true, text: ev.data })
        else if (ev.type === 'error') patchLast({ error: ev.data, streaming: false })
        else if (ev.type === 'done') patchLast({ id: ev.message_id, streaming: false })
      })
      patchLast({ streaming: false }); convs.reload(true)
    } catch (e) { if (e.name !== 'AbortError') patchLast({ error: errMsg(e, e.message), streaming: false, text: '' }) } finally { setBusy(false) }
  }, [activeId, asOf, busy, convs])

  // Entry points from Home: ask a question or open a conversation.
  useEffect(() => {
    if (started.current) return; started.current = true
    if (loc.state?.open) open(loc.state.open)
    else if (loc.state?.ask) send(loc.state.ask, null)
    nav(loc.pathname + loc.search, { replace: true, state: null })
  }, [])  // eslint-disable-line

  const feedback = async (m, helpful) => {
    try { await chatApi.feedback(m.id, helpful); setMsgs((xs) => xs.map((x) => (x.id === m.id ? { ...x, helpful } : x))); toast('Thanks for your feedback') } catch (e) { toast(errMsg(e), 'err') }
  }
  const lastQuestion = () => [...msgs].reverse().find((m) => m.role === 'user')?.text
  const regenerate = () => { const q = lastQuestion(); if (!q) return; setMsgs((m) => m.slice(0, -2)); send(q) }

  return (
    <div className="chatwrap"><div className="chat">
      <div className="cl">
        <div style={{ padding: 12 }}><button className="btn pr" style={{ width: '100%', justifyContent: 'center' }} onClick={fresh}><Icon name="plus" />New conversation</button></div>
        <div className="lst">
          {search && <div className="xs mu" style={{ padding: '0 10px 8px' }}>Results for “{search}” · <a href="/assistant" style={{ color: 'var(--p)' }} onClick={(e) => { e.preventDefault(); nav('/assistant') }}>clear</a></div>}
          {convs.loading && !convs.data && <Skeleton rows={4} />}
          {convs.error && <ErrorState message={convs.error} onRetry={convs.reload} />}
          {convs.data && !convs.data.conversations.length && <div className="xs mu" style={{ padding: 10 }}>{search ? 'No matching conversations.' : 'Your conversations will appear here.'}</div>}
          {convs.data?.conversations.map((c) => (
            <div key={c.id} className={`ci ${c.id === activeId ? 'on' : ''}`} onClick={() => open(c.id)}>
              <div className="row"><b>{c.title}</b><button className="del" aria-label="Delete conversation" onClick={(e) => { e.stopPropagation(); setDel(c) }}><Icon name="trash" size={15} /></button></div>
              <span className="xs mu">{fmtTime(c.updated_at)}</span></div>))}
        </div>
      </div>
      <div className="cm">
        <div className="cbar"><b>{activeId ? (convs.data?.conversations.find((c) => c.id === activeId)?.title || 'Conversation') : 'New conversation'}</b><span className="sp" />
          <label style={{ margin: 0, fontWeight: 500 }} className="xs mu" htmlFor="asof">Answer as of</label>
          <input id="asof" type="date" className="in" style={{ width: 'auto', padding: '4px 8px' }} value={asOf} onChange={(e) => setAsOf(e.target.value)} title="Leave empty for the current policy" />
          {asOf && <button className="btn sm" onClick={() => setAsOf('')}>Today</button>}
          {msgs.length > 0 && <button className="btn sm" onClick={fresh}>Clear</button>}</div>
        <div className="msgs" ref={scroller}><div className="mw">
          {loadingMsgs && <Skeleton rows={4} />}
          {!loadingMsgs && msgs.length === 0 && (
            <div style={{ textAlign: 'center', marginTop: 60 }}><div className="logo" style={{ margin: '0 auto 12px', width: 40, height: 40 }}>C5</div>
              <h3 style={{ fontSize: 18 }}>How can I help?</h3><div className="mu">Ask about store procedures, promotions or safety rules.</div>
              <div className="sg" style={{ justifyContent: 'center' }}>{(sug.data?.suggestions || []).map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div></div>)}
          {msgs.map((m, i) => <Message key={i} m={m} last={i === msgs.length - 1} busy={busy} onFeedback={feedback} onRegenerate={regenerate} onRetry={regenerate} />)}
        </div></div>
        <div className="comp"><div className="cw">
          <div className="cb"><textarea rows={1} value={input} placeholder="Ask a follow-up or a new question…" onChange={(e) => setInput(e.target.value)} maxLength={2000} aria-label="Message"
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(input) } }} />
            <button className="btn pr sm" disabled={busy || !input.trim()} onClick={() => send(input)} aria-label="Send"><Icon name="send" /></button></div>
          <div className="xs mu" style={{ marginTop: 6 }}>Answers use only documents you can access and cite their sources.{isAdmin ? ' You are querying as Administrator (all documents).' : ''}</div>
        </div></div>
      </div>
    </div>
    {del && <Confirm title="Delete conversation" message={`Delete “${del.title}”? This cannot be undone.`} onClose={() => setDel(null)}
      onConfirm={async () => { try { await chatApi.remove(del.id); if (del.id === activeId) fresh(); convs.reload(true); toast('Conversation deleted') } catch (e) { toast(errMsg(e), 'err') } setDel(null) }} />}
    </div>
  )
}
