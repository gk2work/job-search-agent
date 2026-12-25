import Problem from './Problem'
import { useAction } from './useAction'

function Summary({ options, profile }) {
  const names = profile.domains.map((id) => options.domains.find((d) => d.id === id)?.name ?? id)
  return (
    <p>
      {names.join(', ')}. {profile.years} years. {profile.cities.join(', ') || 'Anywhere in India'}.{' '}
      {profile.skills.length} skills.
    </p>
  )
}

export default function ChooseProfile({ options, here, account, onChoose }) {
  const { busy, error, run } = useAction()
  return (
    <section className="card narrow">
      <h1 tabIndex={-1}>Which profile do you want to keep?</h1>
      <p className="lead">
        Your account already has a profile, and this browser has a different one. The other one will be deleted.
      </p>
      <Problem>{error}</Problem>
      <ul className="found">
        <li>
          <h2>From this browser</h2>
          <Summary options={options} profile={here} />
          <button disabled={busy} onClick={() => run(() => onChoose(here))}>
            Keep this browser’s profile
          </button>
        </li>
        <li>
          <h2>From your account</h2>
          <Summary options={options} profile={account} />
          <button disabled={busy} onClick={() => run(() => onChoose(account))}>
            Keep my account’s profile
          </button>
        </li>
      </ul>
    </section>
  )
}
