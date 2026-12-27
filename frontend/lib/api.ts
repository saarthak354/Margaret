const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

export class ApiError extends Error {
  status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

type FetchOptions = {
  method?: string
  body?: unknown
  token?: string
  isFormData?: boolean
}

export async function apiClient(path: string, options: FetchOptions = {}) {
  const { method = 'GET', body, token, isFormData = false } = options

  const headers: Record<string, string> = {}

  if (token) {
    headers['Authorization'] = `Bearer ${token}`
  }

  if (!isFormData && body) {
    headers['Content-Type'] = 'application/json'
  }

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: isFormData ? (body as BodyInit) : body ? JSON.stringify(body) : undefined,
  })

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: 'Request failed' }))
    // FastAPI validation errors (422) arrive as a list of { msg, loc } objects
    const detail = Array.isArray(error.detail)
      ? error.detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join('; ')
      : error.detail
    throw new ApiError(detail || `API error: ${res.status}`, res.status)
  }

  return res.json()
}
