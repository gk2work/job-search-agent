import { useEffect, useState } from 'react'
import { findJobs, trackJob } from './api'
import Elsewhere from './Elsewhere'
import { activeCount, choices, narrow, NO_FILTERS, sortJobs } from './filters'
import Icon from './Icon'
import { BANDS, Monogram, posted, Score } from './JobParts'
import Problem from './Problem'
import { go } from './route'
import { STATUSES } from './statuses'
import { useAction } from './useAction'

const PAGE = 20
const FEW = 6

function Skills({ label, names, kind }) {
  if (names.length === 0) return null
  const shown = names.slice(0, FEW)
  return (
    <div>
      <dt>{label}</dt>
      <dd className="tags">
        {shown.map((name) => (
          <span key={name} className={`tag ${kind}`}>
            {name}
          </span>
        ))}
        {names.length > FEW && <span className="more">and {names.length - FEW} more</span>}
      </dd>
    </div>
  )
}

function Actions({ job, user, guard, onSignIn }) {
  const [tracked, setTracked] = useState(job.tracked)
  const { busy, error, run } = useAction()
  const save = () => run(async () => setTracked(await guard(trackJob({ job: job.id }))))

  return (
    <>
      <div className="row">
        <a className="button soft" href={`#/apply/${job.id}`}>
          Prepare application
        </a>
        {user && tracked ? (
          <a className="saved" role="status" href="#/tracker">
            <Icon name="check" />
            In your tracker: {STATUSES[tracked.status]}
          </a>
        ) : (
          onSignIn && (
            <button
              disabled={busy}
              aria-label={`Save ${job.title}`}
              onClick={() => (user ? save() : onSignIn('jobs'))}
            >
              <Icon name="bookmark" />
              Save
            </button>
          )
        )}
      </div>
      <Problem>{error}</Problem>
    </>
  )
}

function Job({ job, ...account }) {
  return (
    <li className="card job">
      <div className="job-head">
        <Monogram company={job.company} />
        <div className="job-title">
          <h2>
            {job.url ? (
              <a href={job.url} target="_blank" rel="noopener noreferrer">
                {job.title}
                <Icon name="external" />
                <span className="hidden"> (opens the employer’s page)</span>
              </a>
            ) : (
              job.title
            )}
          </h2>
          <p className="facts">
            <strong>{job.company}</strong>
            <span>{job.cities.join(', ') || job.location}</span>
            {job.posted_on && <span>{posted(job.posted_on)}</span>}
          </p>
        </div>
        <Score score={job.score} band={job.band} />
      </div>
      <dl>
        <div>
          <dt>Domain</dt>
          <dd>{job.domain}</dd>
        </div>
        <div>
          <dt>Experience</dt>
          <dd>{job.experience}</dd>
        </div>
        <Skills label="You have" names={job.has} kind="has" />
        <Skills label="Similar tools" names={job.similar} kind="similar" />
        <Skills label="Not in your profile" names={job.missing} kind="missing" />
      </dl>
      {job.more.length > 0 && (
        <p className="facts">
          <span>Also advertised as:</span>
          {job.more.map((url, i) => (
            <a key={url} href={url} target="_blank" rel="noopener noreferrer">
              advert {i + 2}
            </a>
          ))}
        </p>
      )}
      <Actions job={job} {...account} />
    </li>
  )
}

function Filter({ title, name, jobs, filters, onChange, label = (v) => v }) {
  const [all, setAll] = useState(false)
  const found = choices(jobs, filters, name)
  if (found.length < 2) return null
  const chosen = filters[name]
  const shown = all ? found : found.filter(([value], i) => i < FEW || chosen.includes(value))
  return (
    <fieldset>
      <legend>{title}</legend>
      {shown.map(([value, count]) => (
        <label key={value} className="option">
          <input
            type="checkbox"
            checked={chosen.includes(value)}
            onChange={() =>
              onChange({
                [name]: chosen.includes(value) ? chosen.filter((v) => v !== value) : [...chosen, value],
              })
            }
          />
          <span>{label(value)}</span>
          <span className="count">{count}</span>
        </label>
      ))}
      {found.length > FEW && (
        <button type="button" className="link small" onClick={() => setAll(!all)}>
          {all ? 'Show fewer' : `Show all ${found.length}`}
        </button>
      )}
    </fieldset>
  )
}

function Board({ jobs, ...account }) {
  const [filters, setFilters] = useState(NO_FILTERS)
  const [order, setOrder] = useState('match')
  const [limit, setLimit] = useState(PAGE)
  const [open, setOpen] = useState(false) // small screens only
  const change = (values) => {
    setFilters((f) => ({ ...f, ...values }))
    setLimit(PAGE)
  }
  const found = sortJobs(narrow(jobs, filters), order)
  const active = activeCount(filters)
  const shared = { jobs, filters, onChange: change }

  return (
    <div className="board">
      <button className="filter-toggle" aria-expanded={open} aria-controls="filters" onClick={() => setOpen(!open)}>
        <Icon name="filter" />
        Filters{active > 0 && ` (${active})`}
      </button>
      <aside id="filters" className={open ? 'filters open' : 'filters'} aria-label="Filters">
        <div className="filters-head">
          <h2>Filters</h2>
          {active > 0 && (
            <button className="link small" onClick={() => change(NO_FILTERS)}>
              Clear all
            </button>
          )}
        </div>
        <label htmlFor="find">Search these jobs</label>
        <input
          id="find"
          type="search"
          placeholder="Title, company or skill"
          value={filters.text}
          onChange={(e) => change({ text: e.target.value })}
        />
        <Filter title="Match" name="band" label={(v) => BANDS[v]} {...shared} />
        <Filter title="City" name="city" {...shared} />
        <Filter title="Domain" name="domain" {...shared} />
        <Filter title="Company" name="company" {...shared} />
        <label htmlFor="days">Date posted</label>
        <select id="days" value={filters.days} onChange={(e) => change({ days: e.target.value })}>
          <option value="">Any time</option>
          <option value="7">Past week</option>
          <option value="30">Past month</option>
          <option value="90">Past 3 months</option>
        </select>
      </aside>

      <div>
        <div className="board-head">
          <p role="status">
            {active > 0 ? `${found.length} of ${jobs.length} jobs` : `${jobs.length} ${jobs.length === 1 ? 'job' : 'jobs'}`}
          </p>
          <div>
            <label htmlFor="order">Sort by</label>
            <select id="order" value={order} onChange={(e) => setOrder(e.target.value)}>
              <option value="match">Best match</option>
              <option value="newest">Newest</option>
            </select>
          </div>
        </div>
        {found.length === 0 && (
          <div className="card empty">
            <p>No jobs fit these filters.</p>
            <button onClick={() => change(NO_FILTERS)}>Clear all filters</button>
          </div>
        )}
        <ul className="jobs">
          {found.slice(0, limit).map((job) => (
            <Job key={job.id} job={job} {...account} />
          ))}
        </ul>
        {found.length > limit && (
          <button className="show-more" onClick={() => setLimit(limit + PAGE)}>
            Show {Math.min(PAGE, found.length - limit)} more jobs
          </button>
        )}
      </div>
    </div>
  )
}

function Loading() {
  return (
    <div className="board" aria-hidden="true">
      <div className="skeleton filters-skeleton" />
      <div>
        {[1, 2, 3].map((i) => (
          <div key={i} className="skeleton" />
        ))}
      </div>
    </div>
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
  const facts = [
    ...names,
    `${profile.years} ${profile.years === 1 ? 'year' : 'years'}`,
    ...(profile.cities.length ? profile.cities : ['Anywhere in India']),
  ]
  const alerts = user?.alerts === 'daily' || user?.alerts === 'weekly'

  return (
    <section>
      <div className="page-head">
        <div>
          <h1 tabIndex={-1}>
            {result
              ? `${result.total} open ${result.total === 1 ? 'job matches' : 'jobs match'} your profile`
              : 'Finding jobs…'}
          </h1>
          <ul className="tags" aria-label="Your profile">
            {facts.map((fact) => (
              <li key={fact} className="tag">
                {fact}
              </li>
            ))}
          </ul>
        </div>
        <div className="row">
          <button onClick={onEdit}>
            <Icon name="edit" />
            Edit profile
          </button>
          {onSignIn && !alerts && (
            <button onClick={() => (user ? go('account') : onSignIn('account'))}>
              <Icon name="mail" />
              Email me new matches
            </button>
          )}
        </div>
      </div>

      <Problem>{error || forget.error}</Problem>
      {(result || error) && (
        <Elsewhere
          key={result?.total === 0}
          domains={options.domains.filter((d) => profile.domains.includes(d.id))}
          cities={profile.cities}
          open={result?.total === 0}
        />
      )}
      {!result && !error && <Loading />}
      {result?.total === 0 && (
        <div className="card empty">
          <p>Nothing matches right now. Try adding a nearby domain, or more cities.</p>
          <button onClick={onEdit}>Edit profile</button>
        </div>
      )}
      {result?.total > 0 && (
        <>
          {profile.skills.length === 0 && (
            <p className="message warn">Your profile has no skills. Add some to get a more useful order.</p>
          )}
          {result.total > result.jobs.length && (
            <p className="help">
              Showing the best {result.jobs.length}. Choose fewer domains or cities in your profile to see the rest.
            </p>
          )}
          <Board jobs={result.jobs} user={user} guard={guard} onSignIn={onSignIn} />
        </>
      )}
      {result && (
        <div className="notes">
          <p>
            The score covers domain, skills, experience and how new the advert is. It is a guide to what to read
            first, not your chance of being hired.
          </p>
          {result.left_out > 0 && (
            <p>
              {result.left_out} more {result.left_out === 1 ? 'job was' : 'jobs were'} left out for asking for much
              more or much less experience than you have.
            </p>
          )}
          <button className="link" disabled={forget.busy} onClick={() => forget.run(onForget)}>
            Delete my profile
          </button>
        </div>
      )}
    </section>
  )
}
