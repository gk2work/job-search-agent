import { useEffect, useState } from 'react'
import { findJobs, trackJob } from './api'
import Problem from './Problem'
import { go } from './route'
import { STATUSES } from './statuses'
import { useAction } from './useAction'

const day = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })

const BANDS = { strong: 'Strong match', good: 'Good match', partial: 'Partial match' }

function Skills({ label, names }) {
  if (names.length === 0) return null
  return (
    <div>
      <dt>{label}</dt>
      <dd>{names.join(', ')}</dd>
    </div>
  )
}

function Save({ job, user, guard, onSignIn }) {
  const [tracked, setTracked] = useState(job.tracked)
  const { busy, error, run } = useAction()

  const prepare = <a href={`#/apply/${job.id}`}>Prepare application</a>

  if (user && tracked)
    return (
      <p className="row" role="status">
        {prepare}
        <a href="#/tracker">In your tracker: {STATUSES[tracked.status]}</a>
      </p>
    )
  return (
    <>
      <div className="row">
        <button
          disabled={busy}
          aria-label={`Save ${job.title}`}
          onClick={() => (user ? run(async () => setTracked(await guard(trackJob({ job: job.id })))) : onSignIn('jobs'))}
        >
          Save
        </button>
        {prepare}
      </div>
      <Problem>{error}</Problem>
    </>
  )
}

function Job({ job, user, guard, onSignIn }) {
  return (
    <li>
      <p className={`fit ${job.band}`}>
        {BANDS[job.band]} <span>{job.score} out of 100</span>
      </p>
      <h2>
        {job.url ? (
          <a href={job.url} target="_blank" rel="noopener noreferrer">
            {job.title}
          </a>
        ) : (
          job.title
        )}
      </h2>
      <p className="facts">
        <strong>{job.company}</strong>
        <span>{job.cities.join(', ') || job.location}</span>
        <span>{job.domain}</span>
        {job.posted_on && <span>Posted {day.format(new Date(job.posted_on))}</span>}
      </p>
      <dl>
        <div>
          <dt>Experience</dt>
          <dd>{job.experience}</dd>
        </div>
        <Skills label="You have" names={job.has} />
        <Skills label="Similar tools" names={job.similar} />
        <Skills label="Not in your profile" names={job.missing} />
      </dl>
      {job.more.length > 0 && (
        <p className="facts">
          Also advertised as:
          {job.more.map((url, i) => (
            <a key={url} href={url} target="_blank" rel="noopener noreferrer">
              advert {i + 2}
            </a>
          ))}
        </p>
      )}
      <Save job={job} user={user} guard={guard} onSignIn={onSignIn} />
    </li>
  )
}

export default function Jobs({ options, profile, user, guard, onSignIn, onEdit, onForget }) {
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const forget = useAction()

  useEffect(() => {
    let current = true
    findJobs(profile).then(
      (r) => current && setResult(r),
      (e) => current && setError(e.message),
    )
    return () => {
      current = false
    }
  }, [profile])

  const names = profile.domains.map((id) => options.domains.find((d) => d.id === id)?.name ?? id)

  return (
    <section>
      <h1 tabIndex={-1}>
        {result ? `${result.total} open ${result.total === 1 ? 'job' : 'jobs'} in your ${names.length === 1 ? 'domain' : 'domains'}` : 'Finding jobs…'}
      </h1>
      <p className="lead">
        {names.join(', ')}. {profile.years} years. {profile.cities.join(', ') || 'Anywhere in India'}.
      </p>
      <div className="actions">
        <button onClick={onEdit}>Edit profile</button>
        {user?.alerts !== 'daily' && user?.alerts !== 'weekly' && (
          <button onClick={() => (user ? go('account') : onSignIn('account'))}>Email me new matches</button>
        )}
        <button className="link" disabled={forget.busy} onClick={() => forget.run(onForget)}>
          Delete my profile
        </button>
      </div>

      <Problem>{error || forget.error}</Problem>
      {result?.total === 0 && (
        <p className="message warn">
          Nothing matches right now. Try adding a nearby domain or removing the city filter.
        </p>
      )}
      {result?.total > 0 && (
        <>
          <p className="quiet">
            Best match first, scored on domain, skills, experience and how new the advert is.
            {result.jobs.length < result.total && ` Showing the first ${result.jobs.length}.`} The score is a
            guide to what to read first, not your chance of being hired.
          </p>
          {profile.skills.length === 0 && (
            <p className="message warn">Your profile has no skills. Add some to get a more useful order.</p>
          )}
          <ul className="jobs">
            {result.jobs.map((job) => (
              <Job key={job.id} job={job} user={user} guard={guard} onSignIn={onSignIn} />
            ))}
          </ul>
        </>
      )}
      {result?.left_out > 0 && (
        <p className="quiet">
          {result.left_out} more {result.left_out === 1 ? 'job was' : 'jobs were'} left out for asking for much
          more or much less experience than you have.
        </p>
      )}
    </section>
  )
}
