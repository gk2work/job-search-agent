import assert from 'node:assert/strict'
import { test } from 'node:test'
import { experience, writeLetter } from './letter.js'

const job = {
  title: 'DFT Engineer',
  company: 'Arm',
  has: [{ skill: 'Tessent' }, { skill: 'ATPG' }],
  similar: [{ skill: 'VCS', knows: 'Questa' }],
  missing: [{ skill: 'SpyGlass' }],
}
const facts = { name: 'Asha Rao', job, years: 3.4, domains: ['Design for Test'], lines: ['Inserted scan'] }

test('the letter says only what the person confirmed', () => {
  const letter = writeLetter(facts)
  assert.match(letter, /DFT Engineer role at Arm/)
  assert.match(letter, /over 3 years of experience in Design for Test/)
  assert.match(letter, /worked with Tessent and ATPG/)
  assert.match(letter, /also know Questa, which does the same job as VCS/)
  assert.match(letter, /\n- Inserted scan\n/)
  assert.match(letter, /Regards,\nAsha Rao\n$/)
  assert.doesNotMatch(letter, /SpyGlass/)
})

test('a fresher with nothing chosen still gets a sensible letter', () => {
  const empty = { ...job, has: [], similar: [] }
  const letter = writeLetter({ ...facts, name: '', job: empty, years: 0, lines: [] })
  assert.match(letter, /my first role in Design for Test/)
  assert.doesNotMatch(letter, /undefined|worked with|closest to this role/)
  assert.match(letter, /Regards,\n$/)
})

test('experience is never rounded up', () => {
  assert.deepEqual([0.5, 1, 1.3, 2.9, 12].map(experience), [
    'under a year',
    '1 year',
    'over 1 year',
    'over 2 years',
    '12 years',
  ])
})
