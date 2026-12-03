import React, { createContext, useContext, useEffect, useState } from 'react'
import { authApi, session } from '../services/api'

const Ctx = createContext(null)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(session.user())
  const [ready, setReady] = useState(!session.token())

  useEffect(() => {
    // Validate the stored token against the server (role may have changed / account disabled).
    if (!session.token()) return
    authApi.me().then((r) => { setUser(r.data); session.save(session.token(), r.data) })
      .catch(() => { session.clear(); setUser(null) }).finally(() => setReady(true))
  }, [])

  const login = async (username, password) => {
    const { data } = await authApi.login(username, password)
    session.save(data.access_token, data.user); setUser(data.user)
    return data.user
  }
  const logout = async () => {
    try { await authApi.logout() } catch { /* token may already be invalid */ }
    session.clear(); setUser(null)
  }
  return <Ctx.Provider value={{ user, ready, login, logout, isAdmin: user?.role === 'admin' }}>{children}</Ctx.Provider>
}
