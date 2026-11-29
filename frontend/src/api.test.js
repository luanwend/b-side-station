import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, getToken, setToken } from './api.js'

describe('API integration state', () => {
  afterEach(() => {
    setToken(null)
    localStorage.clear()
    vi.unstubAllGlobals()
  })

  it('announces when Deezer data came from stale cache', async () => {
    const listener = vi.fn()
    window.addEventListener('integration:stale', listener, { once: true })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}', {
      status: 200,
      headers: { 'Content-Type': 'application/json', 'X-Deezer-Cache': 'stale' },
    })))
    await api.get('/home')
    expect(listener).toHaveBeenCalledOnce()
  })

  it('keeps access tokens out of persistent browser storage', () => {
    localStorage.setItem('bside_station_token', 'legacy-token')
    setToken('memory-token')
    expect(getToken()).toBe('memory-token')
    expect(localStorage.getItem('bside_station_token')).toBeNull()
  })

  it('rotates the session and retries once after an expired access token', async () => {
    document.cookie = 'csrf_refresh_token=test-csrf'
    setToken('expired-token')
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(new Response('{"error":"expired"}', {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      }))
      .mockResolvedValueOnce(new Response('{"token":"fresh-token","user":{"id":1}}', {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }))
      .mockResolvedValueOnce(new Response('{"ok":true}', {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }))
    vi.stubGlobal('fetch', fetchMock)

    await expect(api.get('/home')).resolves.toEqual({ ok: true })
    expect(getToken()).toBe('fresh-token')
    expect(fetchMock).toHaveBeenCalledTimes(3)
    expect(fetchMock.mock.calls[1][1].headers['X-CSRF-TOKEN']).toBe('test-csrf')
  })
})
