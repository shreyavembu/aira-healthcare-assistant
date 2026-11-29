import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, setUnauthorizedHandler, tokenStore } from './api'
import type { Portal, RegisterResult, User } from './types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string, portal?: Portal) => Promise<User>
  /** Re-read the signed-in user (e.g. after a doctor's application status changes). */
  refresh: () => Promise<User | null>
  /** Creates the account; the user is NOT logged in until the emailed code is confirmed. */
  register: (data: Record<string, unknown>) => Promise<RegisterResult>
  verifyEmail: (email: string, code: string) => Promise<User>
  resendVerification: (email: string) => Promise<void>
  logout: () => void
  /** true right after the user signed out themselves (as opposed to a session that expired) */
  signedOut: boolean
}

const AuthContext = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const [signedOut, setSignedOut] = useState(false)

  const logout = useCallback(() => {
    tokenStore.clear()
    setUser(null)
    setSignedOut(true)
  }, [])

  const expire = useCallback(() => {  // token rejected by the server: sign in again where the user was
    tokenStore.clear()
    setUser(null)
  }, [])

  useEffect(() => {
    setUnauthorizedHandler(expire)
    if (!tokenStore.get()) {
      setLoading(false)
      return
    }
    api.get<User>('/auth/me').then(setUser).catch(() => tokenStore.clear()).finally(() => setLoading(false))
  }, [expire])

  const refresh = useCallback(async () => {
    if (!tokenStore.get()) return null
    const me = await api.get<User>('/auth/me')
    setUser(me)
    return me
  }, [])

  const login = async (email: string, password: string, portal?: Portal) => {
    const res = await api.post<{ access_token: string; user: User }>('/auth/login', { email, password, portal })
    tokenStore.set(res.access_token)
    setSignedOut(false)
    setUser(res.user)
    return res.user
  }

  const register = (data: Record<string, unknown>) => api.post<RegisterResult>('/auth/register', data)

  const verifyEmail = async (email: string, code: string) => {
    const res = await api.post<{ access_token: string; user: User }>('/auth/verify-email', { email, code })
    tokenStore.set(res.access_token)
    setSignedOut(false)
    setUser(res.user)
    return res.user
  }

  const resendVerification = async (email: string) => {
    await api.post('/auth/resend-verification', { email })
  }

  return <AuthContext.Provider value={{ user, loading, login, refresh, register, verifyEmail, resendVerification, logout, signedOut }}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
