import assert from 'node:assert/strict'
import { test } from 'node:test'
import { activeCount, choices, narrow, NO_FILTERS, sortJobs } from './filters.js'

const ago = (days) => new Date(Date.now() - days * 86400000).toISOString().slice(0, 10)
const job = (id, company, cities, band, days, has = []) => ({
  id,
  title: `Engineer ${id}`,
  company,
  cities,
  band,
  domain: 'DFT',
  posted_on: days === null ? null : ago(days),
  has,
  similar: [],
  missing: [],
})
const jobs = [
  job(1, 'Arm', ['Bengaluru', 'Noida'], 'strong', 40, ['Tessent']),
  job(2, 'Arm', ['Pune'], 'good', 2),
  job(3, 'Intel', ['Bengaluru'], 'good', null),
]
const ids = (filters) => narrow(jobs, { ...NO_FILTERS, ...filters }).map((j) => j.id)

test('filters combine, and choices within one filter widen it', () => {
  assert.deepEqual(ids({}), [1, 2, 3])
  assert.deepEqual(ids({ city: ['Bengaluru'] }), [1, 3])
  assert.deepEqual(ids({ city: ['Bengaluru', 'Pune'], company: ['Arm'] }), [1, 2])
  assert.deepEqual(ids({ text: 'tessent arm' }), [1])
  assert.deepEqual(ids({ days: '7' }), [2])
})

test('counts say what choosing an option would show', () => {
  const filters = { ...NO_FILTERS, company: ['Arm'] }
  assert.deepEqual(choices(jobs, filters, 'city'), [['Bengaluru', 1], ['Noida', 1], ['Pune', 1]])
  assert.deepEqual(choices(jobs, NO_FILTERS, 'band'), [['strong', 1], ['good', 2]]) // best first
  assert.deepEqual(choices(jobs, filters, 'company'), [['Arm', 2], ['Intel', 1]])
})

test('newest first puts undated adverts last', () => {
  assert.deepEqual(sortJobs(jobs, 'newest').map((j) => j.id), [2, 1, 3])
  assert.deepEqual(sortJobs(jobs, 'match').map((j) => j.id), [1, 2, 3])
  assert.equal(activeCount({ ...NO_FILTERS, text: ' ', city: ['Pune'], days: '7' }), 2)
})
