import { useEffect, useState } from 'react'
import { findJobs } from './api'

const day = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })

function experience({ experience_min: low, experience_max: high }) {
  if (low == null) return 'Experience not stated'
  return high ? `${low}–${high} years` : `${low}+ years`
}

export default function Jobs({ options, profile, onEdit, onForget }) {
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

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
        <button className="link" onClick={onForget}>
          Delete my profile
        </button>
      </div>

      {error && (
        <p className="message bad" role="alert">
          {error}
        </p>
      )}
      {result?.total === 0 && (
        <p className="message warn">
          Nothing matches right now. Try adding a nearby domain or removing the city filter.
        </p>
      )}
      {result?.total > 0 && (
        <>
          <p className="quiet">
            Newest first.
            {result.jobs.length < result.total && ` Showing the first ${result.jobs.length}.`} These aren’t
            ranked by fit yet. Where a job doesn’t state its experience, check that the level suits you.
          </p>
          <ul className="jobs">
            {result.jobs.map((job, i) => (
              <li key={job.url ?? i}>
                <h2>
                  {job.url ? (
                    <a href={job.url} target="_blank" rel="noopener noreferrer">
                      {job.title}
                    </a>
                  ) : (
                    job.title
                  )}
                </h2>
                <p>
                  <strong>{job.company}</strong>
                  <span>{job.cities.join(', ') || job.location}</span>
                  <span>{experience(job)}</span>
                  <span>{job.domain}</span>
                  {job.posted_on && <span>Posted {day.format(new Date(job.posted_on))}</span>}
                </p>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
