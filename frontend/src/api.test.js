import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api.js'

describe('API integration state', () => {
  afterEach(() => vi.unstubAllGlobals())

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
})
