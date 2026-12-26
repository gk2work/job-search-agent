// Ready-made searches on other job sites. We only link to them and never read their jobs.

const short = (city) => city.split(' / ')[0]
const place = (city) => (city ? `${short(city)}, India` : 'India')
const address = (base, values) => `${base}?${new URLSearchParams(values)}`

const slug = (text) =>
  text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
// These sites' own pages use the city's older name.
const inCity = (city) => (city ? `-in-${slug(short(city).replace('Bengaluru', 'Bangalore'))}` : '')

export function searchesFor(title, city) {
  return [
    {
      site: 'LinkedIn',
      url: address('https://www.linkedin.com/jobs/search/', { keywords: title, location: place(city) }),
    },
    {
      site: 'Google',
      // udm=8 opens the jobs tab
      url: address('https://www.google.com/search', { q: `${title} jobs in ${place(city)}`, udm: '8' }),
    },
    { site: 'Naukri', url: `https://www.naukri.com/${slug(title)}-jobs${inCity(city)}` },
    {
      site: 'Indeed',
      url: address('https://in.indeed.com/jobs', city ? { q: title, l: short(city) } : { q: title }),
    },
    { site: 'Foundit', url: `https://www.foundit.in/search/${slug(title)}-jobs${inCity(city)}` },
    // Its search address has no place in it.
    { site: city ? 'Hirist (all India)' : 'Hirist', url: `https://www.hirist.tech/search/${slug(title)}` },
  ]
}

/** Instahyre has pages for a skill, not for each job title. */
export const allVlsiSearches = (city) => [
  { site: 'Instahyre', url: `https://www.instahyre.com/vlsi-jobs${inCity(city)}/` },
]
