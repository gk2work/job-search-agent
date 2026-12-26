import assert from 'node:assert/strict'
import { test } from 'node:test'
import { searchesFor } from './searches.js'

const parts = ({ url }) => [new URL(url).hostname, Object.fromEntries(new URL(url).searchParams)]

test('searches name the job and the city', () => {
  const [linkedin, google] = searchesFor('DFT engineer', 'Noida / Delhi NCR').map(parts)
  assert.deepEqual(linkedin, ['www.linkedin.com', { keywords: 'DFT engineer', location: 'Noida, India' }])
  assert.deepEqual(google, ['www.google.com', { q: 'DFT engineer jobs in Noida, India', udm: '8' }])
})

test('without a city they cover India, and odd characters stay in the search', () => {
  const [linkedin] = searchesFor('R&D = chip #1', '').map(parts)
  assert.deepEqual(linkedin[1], { keywords: 'R&D = chip #1', location: 'India' })
})
