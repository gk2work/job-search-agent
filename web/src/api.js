async function request(path, options) {
  let response
  try {
    response = await fetch(path, options)
  } catch (cause) {
    throw new Error('We could not reach the server. Check your connection and try again.', { cause })
  }
  const body = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : null
    throw new Error(detail ?? 'Something went wrong on our side. Please try again.')
  }
  return body
}

export const getOptions = () => request('/api/options')

export const readCv = (file) => request('/api/cv', { method: 'POST', body: file })

export const findJobs = ({ domains, years, cities, skills }) =>
  request('/api/jobs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ domains, years, cities, skills }),
  })
