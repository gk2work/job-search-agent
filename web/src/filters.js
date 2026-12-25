// Narrowing and sorting the job list, done in the browser on the list already loaded.

export const NO_FILTERS = { text: '', band: [], city: [], company: [], domain: [], days: '' }

const values = {
  band: (job) => [job.band],
  city: (job) => job.cities,
  company: (job) => [job.company],
  domain: (job) => [job.domain],
}
const BAND_ORDER = ['strong', 'good', 'partial']
const DAY = 24 * 60 * 60 * 1000

function matchesText(job, text) {
  const words = text.toLowerCase().split(/\s+/).filter(Boolean)
  const all = [job.title, job.company, job.domain, ...job.cities, ...job.has, ...job.similar, ...job.missing]
  const where = all.join(' ').toLowerCase()
  return words.every((w) => where.includes(w))
}

function passes(job, filters, except) {
  if (!matchesText(job, filters.text)) return false
  if (filters.days) {
    if (!job.posted_on || Date.now() - new Date(job.posted_on) > (Number(filters.days) + 1) * DAY) return false
  }
  return Object.entries(values).every(
    ([name, read]) =>
      name === except || filters[name].length === 0 || read(job).some((v) => filters[name].includes(v)),
  )
}

export const narrow = (jobs, filters) => jobs.filter((job) => passes(job, filters))

/** Choices for one filter with the number of jobs each would show, given the other filters. */
export function choices(jobs, filters, name) {
  const counts = new Map()
  for (const job of jobs) {
    const counted = passes(job, filters, name) ? 1 : 0
    for (const v of values[name](job)) counts.set(v, (counts.get(v) ?? 0) + counted)
  }
  if (name === 'band') return BAND_ORDER.filter((b) => counts.has(b)).map((b) => [b, counts.get(b)])
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
}

export function sortJobs(jobs, order) {
  if (order !== 'newest') return jobs // the server sends the best match first
  return [...jobs].sort((a, b) => (b.posted_on ?? '').localeCompare(a.posted_on ?? ''))
}

export const activeCount = (f) =>
  f.band.length + f.city.length + f.company.length + f.domain.length + (f.text.trim() ? 1 : 0) + (f.days ? 1 : 0)
