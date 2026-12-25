// Pieces shared by the job list, the application page and the tracker.

export const BANDS = { strong: 'Strong match', good: 'Good match', partial: 'Partial match' }

/** Initials in place of a logo, so no employer's trademark is used. */
export function Monogram({ company }) {
  const words = company.split(/[\s-]+/).filter(Boolean)
  const letters = words.length > 1 ? words[0][0] + words[1][0] : company.slice(0, 2)
  return (
    <span className="monogram" aria-hidden="true">
      {letters.toUpperCase()}
    </span>
  )
}

export function Score({ score, band }) {
  return (
    <p className={`score ${band}`}>
      <span className="ring" style={{ '--score': score }}>
        <span>
          {score}
          <span className="hidden"> out of 100.</span>
        </span>
      </span>
      {BANDS[band]}
    </p>
  )
}

const day = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
export const asDay = (text) => day.format(new Date(text))

const DAY = 24 * 60 * 60 * 1000
export const daysAgo = (text) => Math.max(0, Math.floor((Date.now() - new Date(text)) / DAY))

export function posted(text) {
  const days = daysAgo(text)
  if (days === 0) return 'Posted today'
  if (days === 1) return 'Posted yesterday'
  return days <= 30 ? `Posted ${days} days ago` : `Posted ${asDay(text)}`
}
