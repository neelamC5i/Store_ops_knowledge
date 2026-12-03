import React from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './context/AuthContext'
import Shell from './components/Shell'
import LoginPage from './pages/LoginPage'
import AdminDashboard from './pages/AdminDashboard'
import AdminDocuments from './pages/AdminDocuments'
import AdminUsers from './pages/AdminUsers'
import AdminAudit from './pages/AdminAudit'
import ChatPage from './pages/ChatPage'
import EmployeeHome from './pages/EmployeeHome'

const home = (user) => (user?.role === 'admin' ? '/dashboard' : '/home')

function Guard({ role, children }) {
  const { user, ready } = useAuth()
  if (!ready) return <div className="empty"><b>Loading…</b></div>
  if (!user) return <Navigate to="/login" replace />
  if (role && user.role !== role) return <Navigate to={home(user)} replace />  // frontend mirrors, backend enforces
  return children
}

export default function App() {
  const { user, ready } = useAuth()
  return (
    <Routes>
      <Route path="/login" element={ready && user ? <Navigate to={home(user)} replace /> : <LoginPage />} />
      <Route element={<Guard><Shell /></Guard>}>
        <Route path="/dashboard" element={<Guard role="admin"><AdminDashboard /></Guard>} />
        <Route path="/documents" element={<Guard role="admin"><AdminDocuments /></Guard>} />
        <Route path="/users" element={<Guard role="admin"><AdminUsers /></Guard>} />
        <Route path="/audit" element={<Guard role="admin"><AdminAudit /></Guard>} />
        <Route path="/home" element={<Guard role="employee"><EmployeeHome /></Guard>} />
        <Route path="/assistant" element={<ChatPage />} />
      </Route>
      <Route path="*" element={<Navigate to={user ? home(user) : '/login'} replace />} />
    </Routes>
  )
}
