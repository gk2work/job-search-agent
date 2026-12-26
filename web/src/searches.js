// Ready-made searches on other job sites. We only link to them: their terms prohibit reading their jobs.

const place = (city) => (city ? `${city.split(' / ')[0]}, India` : 'India')
const address = (base, values) => `${base}?${new URLSearchParams(values)}`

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
  ]
}
