import { deleteAccount, setAlerts } from './api'
import Problem from './Problem'
import { useAction } from './useAction'

const ALERTS = {
  off: 'No emails',
  daily: 'Once a day',
  weekly: 'Once a week',
}

export default function Account({ user, guard, onAlerts, onSignOut, onDeleted }) {
  const { busy, error, run } = useAction()

  const choose = (alerts) =>
    run(async () => {
      await guard(setAlerts(alerts))
      onAlerts(alerts)
    })

  function remove() {
    const sure = window.confirm(
      'Delete your account, profile and tracked jobs? This happens at once and cannot be undone.',
    )
    if (sure)
      run(async () => {
        await guard(deleteAccount())
        onDeleted()
      })
  }

  return (
    <section className="medium">
      <h1 tabIndex={-1}>Your account</h1>
      <p className="lead">Signed in as {user.email}.</p>
      <Problem>{error}</Problem>

      <fieldset className="card part" disabled={busy || !user.profile}>
        <legend>New jobs by email</legend>
        <p className="help">
          {user.profile
            ? 'Only strong and good matches that are new since the last email. If there are none, we send nothing.'
            : 'Add a profile first, so we know which jobs to send.'}
        </p>
        {Object.entries(ALERTS).map(([id, label]) => (
          <label key={id} className="choice">
            <input
              type="radio"
              name="alerts"
              checked={user.alerts === id}
              onChange={() => choose(id)}
            />
            {label}
          </label>
        ))}
        {!user.profile && <a href="#/upload">Add a profile</a>}
      </fieldset>

      <section className="card part">
        <h2>Your data</h2>
        <p className="help">
          Download everything we hold about you, or delete it all. <a href="#/privacy">What we keep</a>
        </p>
        <div className="actions">
          <a className="button" href="/api/me/export" download>
            Download my data
          </a>
          <button className="danger" disabled={busy} onClick={remove}>
            Delete my account
          </button>
        </div>
      </section>

      <section className="card part">
        <button disabled={busy} onClick={() => run(onSignOut)}>
          Sign out
        </button>
      </section>
    </section>
  )
}
