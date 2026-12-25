import { useEffect, useRef, useState } from 'react'
import { getOptions } from './api'
import Confirm from './Confirm'
import Jobs from './Jobs'
import { deleteProfile, loadProfile, saveProfile } from './storage'
import Upload from './Upload'

const STEPS = [
  ['upload', 'Upload'],
  ['confirm', 'Check profile'],
  ['jobs', 'See jobs'],
]

export default function App() {
  const [options, setOptions] = useState(null)
  const [error, setError] = useState('')
  const [profile, setProfile] = useState(loadProfile)
  const [draft, setDraft] = useState(null) // what the CV reader suggested
  const [step, setStep] = useState(() => (loadProfile() ? 'jobs' : 'upload'))
  const main = useRef(null)
  const firstStep = useRef(true)

  useEffect(() => {
    getOptions().then(setOptions, (e) => setError(e.message))
  }, [])

  useEffect(() => {
    if (firstStep.current) {
      firstStep.current = false
      return
    }
    window.scrollTo(0, 0)
    main.current?.querySelector('h1')?.focus()
  }, [step])

  function confirm(confirmed) {
    saveProfile(confirmed)
    setProfile(confirmed)
    setStep('jobs')
  }

  function forget() {
    deleteProfile()
    setProfile(null)
    setDraft(null)
    setStep('upload')
  }

  return (
    <>
      <header className="bar">
        <span className="brand">VLSI jobs</span>
        <ol className="steps" aria-label="Progress">
          {STEPS.map(([id, label]) => (
            <li key={id} aria-current={id === step ? 'step' : undefined}>
              {label}
            </li>
          ))}
        </ol>
      </header>
      <main ref={main}>
        {error && (
          <p className="message bad" role="alert">
            {error}
          </p>
        )}
        {options && step === 'upload' && (
          <Upload
            onRead={(read) => {
              setDraft(read)
              setProfile(null)
              setStep('confirm')
            }}
            onSkip={() => {
              setDraft(null)
              setStep('confirm')
            }}
          />
        )}
        {options && step === 'confirm' && (
          <Confirm
            options={options}
            draft={draft}
            saved={profile}
            onConfirm={confirm}
            onBack={() => setStep('upload')}
          />
        )}
        {options && step === 'jobs' && (
          <Jobs options={options} profile={profile} onEdit={() => setStep('confirm')} onForget={forget} />
        )}
      </main>
    </>
  )
}
