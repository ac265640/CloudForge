// Central API service — all HTTP calls go through here.
// VITE_API_URL is set in .env / docker-compose environment.
import axios from 'axios'

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export const api = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 30_000,
})

// ── Request interceptor — attach Bearer token when available ──────────────
api.interceptors.request.use((config) => {
  const token = sessionStorage.getItem('access_token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// ── Response interceptor — surface meaningful errors ──────────────────────
api.interceptors.response.use(
  (res) => res,
  (err) => {
    const message =
      err.response?.data?.detail ??
      err.response?.data?.message ??
      err.message ??
      'An unexpected error occurred'
    return Promise.reject(new Error(message))
  }
)

// ── Health ────────────────────────────────────────────────────────────────
export const getHealth = () => api.get('/health')

// ── Requests ─────────────────────────────────────────────────────────────
export const listRequests = () => api.get('/requests/')
export const createRequest = (data: unknown) => api.post('/requests/', data)

// ── Deployments ──────────────────────────────────────────────────────────
export const listDeployments = (params?: Record<string, string>) =>
  api.get('/deployments/', { params })
export const getDeployment = (id: string) => api.get(`/deployments/${id}`)
export const triggerDeployment = (id: string) => api.post(`/deployments/${id}/trigger`)
export const triggerDestroy = (id: string) => api.delete(`/deployments/${id}`)
export const updateExpiry = (id: string, expiryDate: string | null) =>
  api.patch(`/deployments/${id}/expiry`, { expiry_date: expiryDate })
export const nukeDeployments = () => api.post('/deployments/nuke')

// ── AI ───────────────────────────────────────────────────────────────────
export const parseNaturalLanguage = (text: string) =>
  api.post('/ai/parse-natural-language', { text })

// ── Optimization & Intelligence ──────────────────────────────────────────
export const getRecommendations = (data: {
  workload_type: string
  expected_users: string
  stateless: boolean
  requested_resource: string
  vm_size?: string
}) => api.post('/api/recommendations/resource-type', data)

export const getAssessmentQuestions = (data: { form_data: unknown }) =>
  api.post('/api/optimization/assess/questions', data)

export const submitAssessment = (data: {
  form_data: unknown
  assessment_answers: Record<string, string>
  request_id?: string
}) => api.post('/api/optimization/assess', data)

export const checkReuseOpportunities = (data: {
  resource_type: string
  resource_config: unknown
  subscription_id?: string
  resource_group?: string
  request_id?: string
}) => api.post('/api/optimization/reuse-check', data)

export const getCleanupRecommendations = () =>
  api.get('/api/optimization/cleanup-recommendations')

export const updateCleanupStatus = (id: string, status: 'actioned' | 'dismissed') =>
  api.patch(`/api/optimization/cleanup/${id}?status=${status}`)

export const getMigrationSuggestions = (params?: { deployment_id?: string }) =>
  api.get('/api/optimization/migration-suggestions', { params })

export const updateMigrationStatus = (id: string, status: 'actioned' | 'dismissed') =>
  api.patch(`/api/optimization/migration/${id}?status=${status}`)

export const analyzeResourceGroup = (data: {
  resource_group_name: string
  subscription_id?: string
}) => api.post('/api/analyze/resource-group', data)

export const previewGeneratedNames = (data: {
  project_name: string
  environment: string
  region: string
  vm_enabled?: boolean
  storage_enabled?: boolean
  vnet_enabled?: boolean
  pe_enabled?: boolean
}) => api.post('/api/naming/preview', data)

export const validateResourceName = (data: {
  name: string
  resource_type: string
}) => api.post('/api/naming/validate', data)

export const parseUploadedTfvars = (formData: FormData) =>
  api.post('/api/terraform/parse-tfvars', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })

