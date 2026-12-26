import assert from 'node:assert/strict'
import { test } from 'node:test'
import { allVlsiSearches, searchesFor } from './searches.js'

const urls = (searches) => Object.fromEntries(searches.map((s) => [s.site, s.url]))

test('searches name the job and the city', () => {
  assert.deepEqual(urls(searchesFor('DFT engineer', 'Noida / Delhi NCR')), {
    LinkedIn: 'https://www.linkedin.com/jobs/search/?keywords=DFT+engineer&location=Noida%2C+India',
    Google: 'https://www.google.com/search?q=DFT+engineer+jobs+in+Noida%2C+India&udm=8',
    Naukri: 'https://www.naukri.com/dft-engineer-jobs-in-noida',
    Indeed: 'https://in.indeed.com/jobs?q=DFT+engineer&l=Noida',
    Foundit: 'https://www.foundit.in/search/dft-engineer-jobs-in-noida',
    'Hirist (all India)': 'https://www.hirist.tech/search/dft-engineer',
  })
  assert.equal(urls(searchesFor('DFT engineer', 'Bengaluru')).Naukri.split('-in-')[1], 'bangalore')
  assert.equal(allVlsiSearches('Bengaluru')[0].url, 'https://www.instahyre.com/vlsi-jobs-in-bangalore/')
})

test('without a city they cover India', () => {
  assert.deepEqual(urls(searchesFor('DFT engineer', '')), {
    LinkedIn: 'https://www.linkedin.com/jobs/search/?keywords=DFT+engineer&location=India',
    Google: 'https://www.google.com/search?q=DFT+engineer+jobs+in+India&udm=8',
    Naukri: 'https://www.naukri.com/dft-engineer-jobs',
    Indeed: 'https://in.indeed.com/jobs?q=DFT+engineer',
    Foundit: 'https://www.foundit.in/search/dft-engineer-jobs',
    Hirist: 'https://www.hirist.tech/search/dft-engineer',
  })
  assert.equal(allVlsiSearches('')[0].url, 'https://www.instahyre.com/vlsi-jobs/')
})

test('odd characters stay inside the search', () => {
  const found = urls(searchesFor('R&D = chip #1', ''))
  assert.equal(new URL(found.LinkedIn).searchParams.get('keywords'), 'R&D = chip #1')
  assert.equal(found.Naukri, 'https://www.naukri.com/r-d-chip-1-jobs')
})
