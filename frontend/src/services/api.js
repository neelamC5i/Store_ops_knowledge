import axios from 'axios'

// In dev, Vite proxies /api -> http://localhost:8000. In production set VITE_API_BASE (or serve behind one origin).
export const API_BASE = import.meta.env.VITE_API_BASE || '/api'
const TOKEN_KEY = 'access_token'
const USER_KEY = 'user'

export const session = {
  token: () => sessionStorage.getItem(TOKEN_KEY),
  user: () => { try { return JSON.parse(sessionStorage.getItem(USER_KEY)) } catch { return null } },
  save: (token, user) => { sessionStorage.setItem(TOKEN_KEY, token); sessionStorage.setItem(USER_KEY, JSON.stringify(user)) },
  clear: () => { sessionStorage.removeItem(TOKEN_KEY); sessionStorage.removeItem(USER_KEY) },
}

const api = axios.create({ baseURL: API_BASE })
api.interceptors.request.use((cfg) => {
  const t = session.token()
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})
api.interceptors.response.use((r) => r, (err) => {
  const isLogin = err.config?.url?.includes('/auth/login')
  if (err.response?.status === 401 && !isLogin) {
    session.clear()
    if (!location.pathname.startsWith('/login')) location.href = '/login'
  }
  return Promise.reject(err)
})

export const errMsg = (e, fallback = 'Something went wrong') => {
  const d = e?.response?.data?.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return d.map((x) => x.msg).join('; ')
  if (e?.code === 'ERR_NETWORK') return 'Cannot reach the server. Check that the backend is running.'
  return e?.message || fallback
}

export const authApi = {
  login: (username, password) => api.post('/auth/login', { username, password }),
  logout: () => api.post('/auth/logout'),
  me: () => api.get('/auth/me'),
  changePassword: (current_password, new_password) => api.post('/auth/change-password', { current_password, new_password }),
}

export const adminApi = {
  dashboard: (days) => api.get('/admin/dashboard', { params: { days } }),
  upload: (file, title) => { const f = new FormData(); f.append('file', file); f.append('title', title); return api.post('/admin/upload', f) },
  approve: (pid, body) => api.post(`/admin/documents/${pid}/approve`, body),
  reject: (pid) => api.post(`/admin/documents/${pid}/reject`),
  documents: (params) => api.get('/admin/documents', { params }),
  retry: (vid) => api.post(`/admin/versions/${vid}/retry`),
  deleteVersion: (vid) => api.delete(`/admin/versions/${vid}`),
  deleteDocument: (id) => api.delete(`/admin/documents/${id}`),
  download: async (vid, name) => {
    const r = await api.get(`/admin/versions/${vid}/file`, { responseType: 'blob' })
    const url = URL.createObjectURL(r.data); const a = document.createElement('a')
    a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url)
  },
  getAccess: (id) => api.get(`/admin/documents/${id}/access`),
  setAccess: (id, body) => api.put(`/admin/documents/${id}/access`, body),
  users: () => api.get('/admin/users'),
  createUser: (b) => api.post('/admin/users', b),
  updateUser: (id, b) => api.patch(`/admin/users/${id}`, b),
  userDocs: (id) => api.get(`/admin/users/${id}/documents`),
  setUserDocs: (id, document_ids) => api.put(`/admin/users/${id}/documents`, { document_ids }),
  audit: (params) => api.get('/admin/audit', { params }),
}

export const chatApi = {
  conversations: (search) => api.get('/chat/conversations', { params: { search: search || undefined } }),
  messages: (id) => api.get(`/chat/conversations/${id}/messages`),
  remove: (id) => api.delete(`/chat/conversations/${id}`),
  feedback: (messageId, helpful) => api.post(`/chat/conversations/${messageId}/feedback`, { helpful }),
  suggestions: () => api.get('/chat/suggestions'),
  stats: () => api.get('/chat/me/stats'),
  /** Streams NDJSON events from /chat/ask-stream; calls onEvent({type,data,...}) for each. */
  async askStream({ question, conversationId, asOfDate, signal }, onEvent) {
    const res = await fetch(`${API_BASE}/chat/ask-stream`, {
      method: 'POST', signal,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${session.token()}` },
      body: JSON.stringify({ question, conversation_id: conversationId || null, as_of_date: asOfDate || null }),
    })
    if (res.status === 401) { session.clear(); location.href = '/login'; return }
    if (!res.ok) {
      let detail = 'Failed to get an answer'
      try { const j = await res.json(); detail = typeof j.detail === 'string' ? j.detail : detail } catch { /* ignore */ }
      throw new Error(detail)
    }
    const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = ''
    for (;;) {
      const { value, done } = await reader.read()
      if (done) break
      buf += dec.decode(value, { stream: true })
      let i
      while ((i = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1)
        if (line) onEvent(JSON.parse(line))
      }
    }
  },
}
