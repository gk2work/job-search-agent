import { useEffect, useRef, useState } from 'react'
import { askForCode, sendCode } from './api'
import Problem from './Problem'
import { useAction } from './useAction'

export default function SignIn({ hasProfile, onSignedIn }) {
  const [email, setEmail] = useState('')
  const [code, setCode] = useState('')
  const [ticket, setTicket] = useState('')
  const { busy, error, run } = useAction()
  const codeInput = useRef(null)

  useEffect(() => {
    if (ticket) codeInput.current?.focus()
  }, [ticket])

  function submitEmail(e) {
    e.preventDefault()
    run(async () => {
      const sent = await askForCode(email)
      setCode('')
      setTicket(sent.ticket)
    })
  }

  function submitCode(e) {
    e.preventDefault()
    run(async () => onSignedIn(await sendCode(ticket, code)))
  }

  return (
    <section className="card narrow">
      <h1 tabIndex={-1}>Sign in or create an account</h1>
      <p className="lead">
        An account lets you track the jobs you apply to and get new matches by email. There is no password: we
        email you a code each time. You can use the rest of the site without one.
      </p>
      {ticket ? (
        <form onSubmit={submitCode}>
          <p role="status">
            We sent a code to <strong>{email.trim()}</strong>. It works for 10 minutes. If it hasn’t arrived in a
            minute or two, check your spam folder.
          </p>
          <label htmlFor="code">8-digit code</label>
          <input
            ref={codeInput}
            id="code"
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={12}
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
          <Problem>{error}</Problem>
          <div className="actions">
            <button className="primary" disabled={busy}>
              {busy ? 'Checking…' : 'Sign in'}
            </button>
            <button className="link" type="button" onClick={() => setTicket('')}>
              Use another address or get a new code
            </button>
          </div>
        </form>
      ) : (
        <form onSubmit={submitEmail}>
          <label htmlFor="email">Email address</label>
          <input
            id="email"
            type="email"
            autoComplete="email"
            maxLength={254}
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
          <Problem>{error}</Problem>
          <p className="quiet">
            We’ll keep your email address
            {hasProfile && ', the profile now saved in this browser'} and the jobs you track until you delete them.
            Your CV is never kept. <a href="#/privacy">More on privacy</a>
          </p>
          <div className="actions">
            <button className="primary" disabled={busy}>
              {busy ? 'Sending…' : 'Email me a code'}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
