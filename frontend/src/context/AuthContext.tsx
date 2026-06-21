import { createContext, useContext, useState, useEffect, ReactNode } from 'react'
import { MsalProvider, useMsal, useIsAuthenticated } from '@azure/msal-react'
import { PublicClientApplication } from '@azure/msal-browser'
import { isMsalConfigured, msalConfig, loginRequest } from '../services/authConfig'
import { api } from '../services/api'

// Initialize MSAL instance if configured
export const msalInstance = isMsalConfigured
  ? new PublicClientApplication(msalConfig)
  : null

export interface UserProfile {
  id: string
  email: string
  displayName: string
  role: 'admin' | 'user'
}

interface AuthContextType {
  isAuthenticated: boolean
  user: UserProfile | null
  loading: boolean
  isMsalEnabled: boolean
  login: () => Promise<void>
  logout: () => Promise<void>
  getToken: () => Promise<string | null>
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

// ── Mock Auth Provider (for Local/Offline Dev) ──────────────────────────────
interface ProviderProps {
  children: ReactNode
}

function MockAuthProvider({ children }: ProviderProps) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const cachedUser = sessionStorage.getItem('mock_user')
    const token = sessionStorage.getItem('access_token')
    if (cachedUser && token === 'mock-dev-token') {
      setUser(JSON.parse(cachedUser))
    }
    setLoading(false)
  }, [])

  const login = async () => {
    setLoading(true)
    try {
      // Simulate API lag
      await new Promise((resolve) => setTimeout(resolve, 800))
      
      const mockUser: UserProfile = {
        id: 'dev-user-001',
        email: 'dev@infraplatform.local',
        displayName: 'Dev User (Offline)',
        role: 'admin',
      }
      
      sessionStorage.setItem('access_token', 'mock-dev-token')
      sessionStorage.setItem('mock_user', JSON.stringify(mockUser))
      setUser(mockUser)
    } finally {
      setLoading(false)
    }
  }

  const logout = async () => {
    sessionStorage.removeItem('access_token')
    sessionStorage.removeItem('mock_user')
    setUser(null)
  }

  const getToken = async () => {
    return 'mock-dev-token'
  }

  return (
    <AuthContext.Provider
      value={{
        isAuthenticated: !!user,
        user,
        loading,
        isMsalEnabled: false,
        login,
        logout,
        getToken,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

// ── MSAL Auth Children Wrapper (Uses MSAL hooks) ──────────────────────────────
function MsalAuthProviderChildren({ children }: ProviderProps) {
  const { instance, accounts } = useMsal()
  const msalAuth = useIsAuthenticated()
  const [user, setUser] = useState<UserProfile | null>(null)
  const [loading, setLoading] = useState(true)

  // Sync session and backend database when MSAL login status changes
  useEffect(() => {
    const syncUser = async () => {
      if (msalAuth && accounts.length > 0) {
        const account = accounts[0]
        instance.setActiveAccount(account)

        try {
          // 1. Silent token acquisition
          const tokenResult = await instance.acquireTokenSilent({
            ...loginRequest,
            account,
          })
          
          const token = tokenResult.accessToken
          sessionStorage.setItem('access_token', token)

          // 2. Fetch authenticated profile from API (verifies & registers user in DB)
          const response = await api.get('/auth/me', {
            headers: { Authorization: `Bearer ${token}` }
          })
          
          setUser({
            id: response.data.id,
            email: response.data.email,
            displayName: response.data.display_name,
            role: response.data.role,
          })
        } catch (err) {
          console.error('Failed to sync authentication state with backend:', err)
          sessionStorage.removeItem('access_token')
          setUser(null)
        }
      } else {
        sessionStorage.removeItem('access_token')
        setUser(null)
      }
      setLoading(false)
    }

    syncUser()
  }, [msalAuth, accounts, instance])

  const login = async () => {
    setLoading(true)
    try {
      await instance.loginPopup(loginRequest)
    } catch (err) {
      console.error('Login popup failed:', err)
      setLoading(false)
    }
  }

  const logout = async () => {
    setLoading(true)
    try {
      sessionStorage.removeItem('access_token')
      setUser(null)
      await instance.logoutPopup()
    } catch (err) {
      console.error('Logout popup failed:', err)
      setLoading(false)
    }
  }

  const getToken = async () => {
    const activeAccount = instance.getActiveAccount() || accounts[0]
    if (!activeAccount) return null
    try {
      const response = await instance.acquireTokenSilent({
        ...loginRequest,
        account: activeAccount,
      })
      sessionStorage.setItem('access_token', response.accessToken)
      return response.accessToken
    } catch (err) {
      console.warn('Silent token retrieval failed, attempting popup...', err)
      try {
        const response = await instance.acquireTokenPopup(loginRequest)
        sessionStorage.setItem('access_token', response.accessToken)
        return response.accessToken
      } catch (popupErr) {
        console.error('Acquire token via popup failed:', popupErr)
        return null
      }
    }
  }

  return (
    <AuthContext.Provider
      value={{
        isAuthenticated: !!user,
        user,
        loading,
        isMsalEnabled: true,
        login,
        logout,
        getToken,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

// ── Unified Auth Provider ────────────────────────────────────────────────────
export function AuthProvider({ children }: ProviderProps) {
  // If MSAL is configured, bootstrap the MSAL Provider, otherwise fallback to Local Dev Mock Provider
  if (isMsalConfigured && msalInstance) {
    return (
      <MsalProvider instance={msalInstance}>
        <MsalAuthProviderChildren>{children}</MsalAuthProviderChildren>
      </MsalProvider>
    )
  }

  return <MockAuthProvider>{children}</MockAuthProvider>
}

// Custom hook to consume authentication
export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
