import { useEffect, useRef, useState } from 'react'
import Account from './Account'
import Apply from './Apply'
import { dropProfile, getMe, getOptions, putProfile, signOut } from './api'
import ChooseProfile from './ChooseProfile'
import Confirm from './Confirm'
import Jobs from './Jobs'
import Privacy from './Privacy'
import { go, useRoute } from './route'
import SignIn from './SignIn'
import StopAlerts from './StopAlerts'
import { deleteAnswers, deleteProfile, loadProfile, sameProfile, saveProfile } from './storage'
import Tracker from './Tracker'
import Upload from './Upload'

const STEPS = [
  ['upload', 'Upload'],
  ['profile', 'Check profile'],
  ['jobs', 'See jobs'],
]
const TITLES = {
  profile: 'Check your profile',
  jobs: 'Your matches',
  apply: 'Prepare your application',
  tracker: 'Your applications',
  'sign-in': 'Sign in',
  choose: 'Choose a profile',
  account: 'Your account',
  privacy: 'Privacy',
  'stop-alerts': 'Stop job emails',
}
const ACCOUNT_PAGES = ['tracker', 'sign-in', 'account', 'stop-alerts']
const PAGES = [
  'upload',
  'profile',
  'jobs',
  'apply',
  'tracker',
  'sign-in',
  'account',
  'privacy',
  'stop-alerts',
]

export default function App() {
  const [page, detail] = useRoute()
  const [options, setOptions] = useState(null)
  const [me, setMe] = useState(null) // { user, contact, accounts } once loaded
  const [error, setError] = useState('')
  const [local, setLocal] = useState(loadProfile) // used only when signed out
  const [draft, setDraft] = useState(null) // what the CV reader suggested
  const [unconfirmed, setUnconfirmed] = useState(false) // a CV was read since the last confirmed profile
  const [clash, setClash] = useState(null) // a different profile was in this browser at sign-in
  const [after, setAfter] = useState('jobs') // where to go after signing in
  const main = useRef(null)
  const shown = useRef(null)

  const user = me?.user ?? null
  const profile = user ? user.profile : local

  const accounts = Boolean(me?.accounts || user) // a site that can't send sign-in codes has none
  const known = PAGES.includes(page) && (accounts || !ACCOUNT_PAGES.includes(page))

  let view = known ? page : profile ? 'jobs' : 'upload'
  if ((view === 'jobs' || view === 'apply') && !profile) view = 'upload'
  if (view === 'account' && !user) view = 'sign-in'
  if (view === 'sign-in' && user) view = clash ? 'choose' : 'account'
  const ready = options && me

  useEffect(() => {
    Promise.all([getOptions(), getMe()]).then(
      ([found, who]) => {
        setOptions(found)
        setMe(who)
      },
      (e) => setError(e.message),
    )
  }, [])

  useEffect(() => {
    document.title = TITLES[view] ? `${TITLES[view]} | VLSI Job` : 'VLSI Job: chip design jobs that fit your CV'
  }, [view])

  useEffect(() => {
    if (!ready || shown.current === view) return
    const first = shown.current === null
    shown.current = view
    if (first) return
    window.scrollTo(0, 0)
    main.current?.querySelector('h1')?.focus()
  }, [view, ready])

  const changeUser = (change) => setMe((m) => ({ ...m, user: m.user && { ...m.user, ...change } }))

  function clear() {
    deleteProfile()
    deleteAnswers()
    setLocal(null)
    setDraft(null)
    setUnconfirmed(false)
    setClash(null)
    setMe((m) => ({ ...m, user: null }))
  }

  // For calls that need an account: when the session has ended, show the sign-in page.
  const guard = (promise) =>
    promise.catch((e) => {
      if (e.status === 401) {
        setMe((m) => ({ ...m, user: null }))
        askToSignIn(view)
      }
      throw e
    })

  function askToSignIn(then) {
    setAfter(then)
    go('sign-in')
  }

  async function keep(chosen) {
    await guard(putProfile(chosen))
    changeUser({ profile: chosen })
  }

  async function confirm(confirmed) {
    if (user) {
      await keep(confirmed)
    } else {
      saveProfile(confirmed)
      setLocal(confirmed)
    }
    setUnconfirmed(false)
    go('jobs')
  }

  async function forget() {
    if (user) {
      await guard(dropProfile())
      changeUser({ profile: null, alerts: 'off' })
    }
    deleteProfile()
    deleteAnswers()
    setLocal(null)
    setDraft(null)
    go('upload')
  }

  function forgetLocal() {
    deleteProfile()
    setLocal(null)
    setClash(null)
  }

  async function signedIn(found) {
    if (local && !found.profile) {
      await putProfile(local)
      found = { ...found, profile: local }
    }
    const differs = local && !sameProfile(local, found.profile)
    if (!differs) forgetLocal()
    setClash(differs ? local : null)
    setMe((m) => ({ ...m, user: found }))
    if (!differs) go(after)
  }

  return (
    <>
      <button className="skip" onClick={() => main.current?.querySelector('h1')?.focus()}>
        Skip to the page
      </button>
      <header className="bar">
        <div className="wrap">
          <a className="brand" href="#/">
            <img src="/favicon.svg" alt="" width="28" height="28" />
            VLSI Job
          </a>
          {ready && (
            <nav aria-label="Main">
              {profile && (
                <a href="#/jobs" aria-current={view === 'jobs' ? 'page' : undefined}>
                  Jobs
                </a>
              )}
              {accounts && (
                <a href="#/tracker" aria-current={view === 'tracker' ? 'page' : undefined}>
                  Tracker
                </a>
              )}
              {!accounts ? null : user ? (
                <a href="#/account" aria-current={view === 'account' ? 'page' : undefined}>
                  Account
                </a>
              ) : (
                <a
                  className="button"
                  href="#/sign-in"
                  aria-current={view === 'sign-in' ? 'page' : undefined}
                  onClick={() => setAfter(view === 'tracker' ? 'tracker' : 'jobs')}
                >
                  Sign in
                </a>
              )}
            </nav>
          )}
        </div>
      </header>
      <main ref={main} className={`wrap page-${view}`}>
        {error && (
          <p className="message bad" role="alert">
            {error}
          </p>
        )}
        {ready && view === 'profile' && (
          <ol className="steps" aria-label="Progress">
            {STEPS.map(([id, label]) => (
              <li key={id} aria-current={id === view ? 'step' : undefined}>
                {label}
              </li>
            ))}
          </ol>
        )}
        {ready && view === 'upload' && (
          <Upload
            options={options}
            signedIn={Boolean(user)}
            onRead={(read) => {
              setDraft(read)
              setUnconfirmed(true)
              go('profile')
            }}
            onSkip={() => {
              setDraft(null)
              setUnconfirmed(false)
              go('profile')
            }}
          />
        )}
        {ready && view === 'profile' && (
          <Confirm
            options={options}
            draft={draft}
            saved={unconfirmed ? null : profile}
            onConfirm={confirm}
            onBack={() => go('upload')}
          />
        )}
        {ready && view === 'jobs' && (
          <Jobs
            options={options}
            profile={profile}
            user={user}
            guard={guard}
            onSignIn={accounts ? askToSignIn : null}
            onEdit={() => go('profile')}
            onForget={forget}
          />
        )}
        {ready && view === 'apply' && (
          <Apply key={detail} id={detail} options={options} profile={profile} user={user} guard={guard} />
        )}
        {ready && view === 'tracker' && (
          <Tracker key={user?.email} user={user} guard={guard} onSignIn={() => askToSignIn('tracker')} />
        )}
        {ready && view === 'sign-in' && <SignIn hasProfile={Boolean(local)} onSignedIn={signedIn} />}
        {ready && view === 'choose' && (
          <ChooseProfile
            options={options}
            here={clash}
            account={user.profile}
            onChoose={async (chosen) => {
              if (chosen === clash) await keep(chosen)
              forgetLocal()
              go(after)
            }}
          />
        )}
        {ready && view === 'account' && (
          <Account
            user={user}
            guard={guard}
            onAlerts={(alerts) => changeUser({ alerts })}
            onSignOut={async () => {
              await signOut()
              clear()
              go('')
            }}
            onDeleted={() => {
              clear()
              go('')
            }}
          />
        )}
        {ready && view === 'privacy' && <Privacy contact={me.contact} accounts={accounts} />}
        {ready && view === 'stop-alerts' && (
          <StopAlerts token={detail} onStopped={() => changeUser({ alerts: 'off' })} />
        )}
      </main>
      <footer>
        <div className="wrap">
          <p>VLSI Job lists jobs from companies’ own career sites. You always apply on theirs.</p>
          <a href="#/privacy">Privacy: what we keep, and how to delete it</a>
        </div>
      </footer>
    </>
  )
}
