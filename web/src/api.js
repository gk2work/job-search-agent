async function request(path, options) {
  let response
  try {
    response = await fetch(path, options)
  } catch (cause) {
    throw new Error('We could not reach the server. Check your connection and try again.', { cause })
  }
  if (response.status === 204) return null
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : null
    const error = new Error(detail ?? 'Something went wrong on our side. Please try again.')
    error.status = response.status
    throw error
  }
  return body
}

const send = (method, path, body) =>
  request(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

const search = ({ domains, years, cities, skills }) => ({ domains, years, cities, skills })

export const getOptions = () => request('/api/options')
export const readCv = (file) => request('/api/cv', { method: 'POST', body: file })
export const findJobs = (profile) => send('POST', '/api/jobs', search(profile))

export const getHelp = (id, profile) => send('POST', `/api/jobs/${id}/help`, search(profile))
export const matchCv = (id, file) => request(`/api/jobs/${id}/cv`, { method: 'POST', body: file })

export const getMe = () => request('/api/me')
export const askForCode = (email) => send('POST', '/api/sign-in', { email })
export const sendCode = (ticket, code) => send('POST', '/api/sign-in/code', { ticket, code })
export const signOut = () => request('/api/sign-out', { method: 'POST' })
export const putProfile = (profile) => send('PUT', '/api/me/profile', search(profile))
export const dropProfile = () => request('/api/me/profile', { method: 'DELETE' })
export const setAlerts = (alerts) => send('PUT', '/api/me/alerts', { alerts })
export const deleteAccount = () => request('/api/me', { method: 'DELETE' })
export const stopAlerts = (token) =>
  request(`/api/stop-alerts/${encodeURIComponent(token)}`, { method: 'POST' })

export const getTracked = () => request('/api/tracked')
export const trackJob = (job) => send('POST', '/api/tracked', job)
export const changeTracked = (id, change) => send('PATCH', `/api/tracked/${id}`, change)
export const untrack = (id) => request(`/api/tracked/${id}`, { method: 'DELETE' })
