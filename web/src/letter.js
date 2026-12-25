// Drafts a cover letter from facts the person has confirmed and lines of their own CV.

const list = (items) =>
  items.length < 2 ? items.join('') : `${items.slice(0, -1).join(', ')} and ${items.at(-1)}`

/** Rounded down, so the letter never claims more than the profile does. */
export function experience(years) {
  const whole = Math.floor(years)
  if (whole === 0) return 'under a year'
  return `${years > whole ? 'over ' : ''}${whole} ${whole === 1 ? 'year' : 'years'}`
}

export function writeLetter({ name, job, years, domains, lines }) {
  const field = list(domains)
  const parts = [
    'Dear hiring team,',
    `I am applying for the ${job.title} role at ${job.company}.`,
    years > 0
      ? `I have ${experience(years)} of experience in ${field}.`
      : `I am looking for my first role in ${field}.`,
  ]
  const has = job.has.slice(0, 5).map((s) => s.skill)
  if (has.length) parts[2] += ` I have worked with ${list(has)}, which your advert asks for.`
  for (const s of job.similar.slice(0, 2))
    parts[2] += ` I also know ${s.knows}, which does the same job as ${s.skill}.`
  if (lines.length)
    parts.push(['The parts of my work closest to this role:', ...lines.map((l) => `- ${l}`)].join('\n'))
  parts.push('I would be glad to talk through any of this.', `Regards,\n${name.trim()}`.trim())
  return parts.join('\n\n') + '\n'
}
