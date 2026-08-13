/**
 * Fetch wrapper for the local backend. Vite proxies /api to 127.0.0.1:8000 in dev.
 */

const BASE = '/api'

/** Error responses are {"error": code, "message": text} (see backend app/api/errors.py). */
export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

type Query = Record<string, string | number | boolean | undefined | null>

export function url(path: string, query?: Query): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  }
  const qs = search.toString()
  return `${BASE}${path}${qs ? `?${qs}` : ''}`
}

async function toApiError(response: Response): Promise<ApiError> {
  let code = 'request_failed'
  let message = response.statusText || 'Request failed.'
  try {
    const body = await response.json()
    if (typeof body?.error === 'string') code = body.error
    if (typeof body?.message === 'string') message = body.message
    // FastAPI validation errors come back under `detail` instead.
    else if (typeof body?.detail === 'string') message = body.detail
  } catch {
    // Non-JSON body; keep the status text.
  }
  return new ApiError(response.status, code, message)
}

async function request<T>(path: string, init?: RequestInit & { query?: Query }): Promise<T> {
  const { query, ...rest } = init ?? {}
  const response = await fetch(url(path, query), {
    ...rest,
    headers: rest.body ? { 'Content-Type': 'application/json', ...rest.headers } : rest.headers,
  })
  if (!response.ok) throw await toApiError(response)
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>(path, { method: 'GET', query }),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(path: string, body: unknown) =>
    request<T>(path, { method: 'PUT', body: JSON.stringify(body) }),
  patch: <T>(path: string, body: unknown) =>
    request<T>(path, { method: 'PATCH', body: JSON.stringify(body) }),
  delete: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
}
