import { useEffect, useState } from 'react'
import { changeTracked, getTracked, trackJob, untrack } from './api'
import { asDay, Monogram } from './JobParts'
import Problem from './Problem'
import { STATUSES } from './statuses'
import { useAction } from './useAction'

const EMPTY = { title: '', company: '', url: '' }

function Entry({ job, guard, onChange, onRemove }) {
  const [note, setNote] = useState(job.note)
  const { busy, error, run } = useAction()

  const change = (values) =>
    run(async () => {
      await guard(changeTracked(job.id, values))
      onChange(values)
    })

  return (
    <li className="card">
      <div className="job-head">
        <Monogram company={job.company} />
        <div className="job-title">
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
            <span>Added {asDay(job.added_at)}</span>
            {job.applied_at && <span>Applied {asDay(job.applied_at)}</span>}
            {job.gone && <span className="gone">No longer advertised</span>}
          </p>
        </div>
      </div>
      <div className="track">
        <div>
          <label htmlFor={`status-${job.id}`}>Status</label>
          <select
            id={`status-${job.id}`}
            value={job.status}
            disabled={busy}
            onChange={(e) => change({ status: e.target.value })}
          >
            {Object.entries(STATUSES).map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </div>
        <div className="note">
          <label htmlFor={`note-${job.id}`}>Notes</label>
          <textarea
            id={`note-${job.id}`}
            rows={2}
            maxLength={2000}
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
      </div>
      <Problem>{error}</Problem>
      <div className="row">
        {note !== job.note && (
          <button disabled={busy} onClick={() => change({ note })}>
            Save notes
          </button>
        )}
        {job.job && job.status === 'saved' && <a href={`#/apply/${job.job}`}>Prepare application</a>}
        <button
          className="link"
          disabled={busy}
          aria-label={`Remove ${job.title}`}
          onClick={() => {
            if (window.confirm('Remove this job and its notes from your tracker?'))
              run(async () => {
                await guard(untrack(job.id))
                onRemove()
              })
          }}
        >
          Remove
        </button>
      </div>
    </li>
  )
}

function AddJob({ guard, onAdded }) {
  const [form, setForm] = useState(EMPTY)
  const { busy, error, run } = useAction()
  const field = (name) => ({
    id: `new-${name}`,
    value: form[name],
    onChange: (e) => setForm((f) => ({ ...f, [name]: e.target.value })),
  })

  function submit(e) {
    e.preventDefault()
    run(async () => {
      await guard(trackJob(form))
      setForm(EMPTY)
      await onAdded()
    })
  }

  return (
    <details className="card">
      <summary>Add a job you found elsewhere</summary>
      <form onSubmit={submit}>
        <label htmlFor="new-title">Job title</label>
        <input type="text" maxLength={200} required {...field('title')} />
        <label htmlFor="new-company">Company</label>
        <input type="text" maxLength={200} required {...field('company')} />
        <label htmlFor="new-url">Link (optional)</label>
        <input type="url" maxLength={2000} placeholder="https://" {...field('url')} />
        <Problem>{error}</Problem>
        <div className="actions">
          <button disabled={busy}>Add job</button>
        </div>
      </form>
    </details>
  )
}

export default function Tracker({ user, guard, onSignIn }) {
  const [jobs, setJobs] = useState(null)
  const [error, setError] = useState('')
  const [only, setOnly] = useState('')
  const signedIn = Boolean(user)

  useEffect(() => {
    if (!signedIn) return
    let current = true
    getTracked().then(
      (found) => current && setJobs(found),
      (e) => current && setError(e.message),
    )
    return () => {
      current = false
    }
  }, [signedIn])

  if (!signedIn)
    return (
      <section className="card narrow">
        <h1 tabIndex={-1}>Track your applications</h1>
        <p className="lead">
          Save jobs, note where each application stands, and see when an advert is taken down. This needs an
          account, so your list is there on every device.
        </p>
        <button className="primary" onClick={onSignIn}>
          Sign in or create an account
        </button>
      </section>
    )

  const shown = jobs?.filter((j) => !only || j.status === only) ?? []
  const count = (status) => jobs.filter((j) => j.status === status).length

  return (
    <section>
      <h1 tabIndex={-1}>Your applications</h1>
      <Problem>{error}</Problem>
      {jobs && (
        <>
          {jobs.length === 0 ? (
            <p className="lead">Nothing here yet. Press “Save” on a job in your list, or add one below.</p>
          ) : (
            <div className="tabs" role="group" aria-label="Show">
              {[['', 'All'], ...Object.entries(STATUSES)].map(([id, label]) => (
                <button key={id} aria-pressed={only === id} onClick={() => setOnly(id)}>
                  {label} <span className="count">{id ? count(id) : jobs.length}</span>
                </button>
              ))}
            </div>
          )}
          <AddJob guard={guard} onAdded={async () => setJobs(await guard(getTracked()))} />
          {jobs.length > 0 && shown.length === 0 && (
            <p className="card empty">No jobs at this stage.</p>
          )}
          <ul className="jobs">
            {shown.map((job) => (
              <Entry
                key={job.id}
                job={job}
                guard={guard}
                onChange={async (values) => {
                  setJobs((list) => list.map((j) => (j.id === job.id ? { ...j, ...values } : j)))
                  // The server sets the date applied.
                  if (values.status) setJobs(await getTracked())
                }}
                onRemove={() => setJobs((list) => list.filter((j) => j.id !== job.id))}
              />
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
