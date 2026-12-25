import { useState } from 'react'
import { deleteAnswers, loadAnswers, saveAnswers } from './storage'

const FIELDS = {
  name: 'Your name',
  notice: 'Notice period',
  location: 'Current city, and whether you would move',
  current: 'Current salary',
  expected: 'Expected salary',
  link: 'LinkedIn, GitHub or portfolio',
}

export default function Answers({ answers, onChange, onCopy }) {
  const [saved, setSaved] = useState(() => loadAnswers() !== null)

  return (
    <>
      <p className="help">
        Most application forms ask for these. Fill in what you like and copy each one when a form asks. They are
        saved only in this browser, never in your account, so avoid this on a shared computer.
      </p>
      {Object.entries(FIELDS).map(([id, label]) => (
        <div key={id} className="answer">
          <label htmlFor={`answer-${id}`}>{label}</label>
          <div className="row">
            <input
              id={`answer-${id}`}
              type="text"
              maxLength={200}
              value={answers[id] ?? ''}
              onChange={(e) => {
                const next = { ...answers, [id]: e.target.value }
                saveAnswers(next)
                setSaved(true)
                onChange(next)
              }}
            />
            <button disabled={!answers[id]} aria-label={`Copy ${label}`} onClick={() => onCopy(answers[id])}>
              Copy
            </button>
          </div>
        </div>
      ))}
      {saved && (
        <button
          className="link"
          onClick={() => {
            deleteAnswers()
            setSaved(false)
            onChange({})
          }}
        >
          Delete these answers
        </button>
      )}
    </>
  )
}
