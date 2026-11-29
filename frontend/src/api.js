let accessToken = null
let refreshPromise = null
const LEGACY_TOKEN_KEY = 'bside_station_token'

export function getToken() {
  return accessToken
}

export function setToken(token) {
  accessToken = token || null
  try {
    // Remove credentials persisted by versions prior to refresh-cookie auth.
    localStorage.removeItem(LEGACY_TOKEN_KEY)
  } catch {
    // Storage may be unavailable; access tokens are never written to it.
  }
}

function cookieValue(name) {
  const prefix = `${encodeURIComponent(name)}=`
  const item = document.cookie.split('; ').find((part) => part.startsWith(prefix))
  return item ? decodeURIComponent(item.slice(prefix.length)) : null
}

async function send(method, path, body, options = {}) {
  const {
    retry = true,
    authentication = true,
    refreshCsrf = false,
  } = options
  const headers = {}
  if (authentication && accessToken) headers.Authorization = `Bearer ${accessToken}`
  if (refreshCsrf) {
    const csrf = cookieValue('csrf_refresh_token')
    if (csrf) headers['X-CSRF-TOKEN'] = csrf
  }
  const isForm = body instanceof FormData
  if (body !== undefined && !isForm) headers['Content-Type'] = 'application/json'

  const response = await fetch(`/api${path}`, {
    method,
    headers,
    credentials: 'same-origin',
    body: body !== undefined ? (isForm ? body : JSON.stringify(body)) : undefined,
  })
  const data = await response.json().catch(() => ({}))

  if (response.headers.get('X-Deezer-Cache') === 'stale') {
    window.dispatchEvent(new Event('integration:stale'))
  }

  if (
    !response.ok
    && retry
    && authentication
    && accessToken
    && (response.status === 401 || response.status === 422)
  ) {
    try {
      await refreshSession()
      return send(method, path, body, { ...options, retry: false })
    } catch {
      setToken(null)
      window.dispatchEvent(new Event('auth:logout'))
    }
  }

  if (!response.ok) {
    throw new Error(data.error || data.msg || `Request failed (${response.status})`)
  }
  return data
}

export async function refreshSession() {
  if (!refreshPromise) {
    refreshPromise = send('POST', '/auth/refresh', {}, {
      retry: false,
      authentication: false,
      refreshCsrf: true,
    })
      .then((data) => {
        setToken(data.token)
        return data
      })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

export async function logoutSession() {
  try {
    await send('POST', '/auth/logout', {}, {
      retry: false,
      authentication: false,
      refreshCsrf: true,
    })
  } finally {
    setToken(null)
  }
}

export const api = {
  get: (path) => send('GET', path),
  post: (path, body) => send('POST', path, body ?? {}),
  put: (path, body) => send('PUT', path, body ?? {}),
  del: (path) => send('DELETE', path),
  upload: (path, body) => send('PUT', path, body),
  refreshSession,
  logoutSession,
}
