export const isDemo = import.meta.env.VITE_DEMO === '1'
export async function api<T>(
  path: string,
  method = 'GET',
  body?: unknown,
): Promise<T> {
  if (import.meta.env.VITE_DEMO === '1')
    return (await import('./demo')).demo(path, method, body) as T
  const res = await fetch('/api' + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    ...((method !== 'GET' && body !== undefined) ? { body: JSON.stringify(body) } : {}),
  })
  if (res.status === 204) return undefined as T
  const data = await res.json()
  if (!res.ok) {
    if (res.status === 401 && path !== '/auth/login')
      window.dispatchEvent(new Event('signed-out'))
    throw Error(data.detail ?? 'Anfrage fehlgeschlagen.')
  }
  return data
}
