import { useState } from 'react'
import { stopAlerts } from './api'
import Problem from './Problem'
import { useAction } from './useAction'

export default function StopAlerts({ token, onStopped }) {
  const [done, setDone] = useState(false)
  const { busy, error, run } = useAction()

  const stop = () =>
    run(async () => {
      await stopAlerts(token)
      setDone(true)
      onStopped()
    })

  return (
    <section className="card narrow">
      <h1 tabIndex={-1}>Stop job emails</h1>
      {done ? (
        <p className="lead" role="status">
          Done. We won’t send you any more job emails. You can turn them on again in your account.
        </p>
      ) : (
        <>
          <p className="lead">Your account, profile and tracked jobs stay as they are.</p>
          <Problem>{error}</Problem>
          <button className="primary" disabled={busy} onClick={stop}>
            Stop the emails
          </button>
        </>
      )}
    </section>
  )
}
