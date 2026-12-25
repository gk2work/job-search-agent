import { useRef, useState } from 'react'
import { readCv } from './api'

const MAX_BYTES = 5 * 1024 * 1024

export default function Upload({ signedIn, onRead, onSkip }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [over, setOver] = useState(false)
  const input = useRef(null)

  async function read(file) {
    if (!file || busy) return
    setError('')
    if (file.size > MAX_BYTES) {
      setError('This file is larger than 5 MB. Please upload a smaller one.')
      return
    }
    setBusy(file.name)
    try {
      onRead(await readCv(file))
    } catch (e) {
      setError(e.message)
      setBusy('')
    }
  }

  return (
    <section>
      <h1 tabIndex={-1}>Find chip design jobs that fit your CV</h1>
      <p className="lead">
        We work out your domain, from RTL and verification to physical design, DFT and analog, then list
        open jobs in India from chip companies’ own career sites.
      </p>

      <div
        className={over ? 'drop over' : 'drop'}
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault()
          setOver(false)
          read(e.dataTransfer.files[0])
        }}
      >
        <input
          ref={input}
          id="cv"
          type="file"
          accept=".pdf,.docx"
          className="hidden"
          tabIndex={-1}
          aria-label="CV file"
          onChange={(e) => {
            read(e.target.files[0])
            e.target.value = ''
          }}
        />
        <button className="primary" disabled={Boolean(busy)} onClick={() => input.current.click()}>
          {busy ? 'Reading your CV…' : 'Choose your CV'}
        </button>
        <p>{busy || 'or drop it here. PDF or Word (.docx), up to 5 MB.'}</p>
      </div>

      {error && (
        <p className="message bad" role="alert">
          {error}
        </p>
      )}

      <p className="quiet">
        We read your CV once to suggest a profile, and don’t keep the file. Your profile is saved{' '}
        {signedIn ? 'in your account' : 'only in this browser'}.
      </p>
      <button className="link" onClick={onSkip} disabled={Boolean(busy)}>
        Fill in a profile without a CV
      </button>
    </section>
  )
}
